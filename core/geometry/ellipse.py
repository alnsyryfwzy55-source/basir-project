"""مطابقة بيضاوية مقاومة للقيم الشاذة (FR-09): RANSAC حتمي (بذرة ثابتة، قاعدة 13) ثم إعادة مطابقة على المقبولين.

الجفن والرموش تُنتج نقاط حافة خاطئة؛ المربعات الصغرى وحدها تنحاز. نقاط الدخل بالبكسل في إطار الفيديو الأصلي.
المسافة المستعملة تقريب شعاعي (rho-1)*(a+b)/2 وليست المسافة الهندسية الدقيقة؛ تكفي لتمييز المقبول من الشاذ.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

SEED = 1234


@dataclass(frozen=True)
class EllipseFit:
    center: tuple[float, float]
    axes: tuple[float, float]      # نصف المحورين
    angle_deg: float
    n_points: int
    n_inliers: int
    rms_px: float
    arc_coverage: float = 1.0      # نسبة المحيط التي تغطيها النقاط المقبولة (1 = كامل)


def residual(p: np.ndarray, cx: float, cy: float, a: float, b: float, ang_deg: float) -> np.ndarray:
    t = np.deg2rad(ang_deg)
    dx, dy = p[:, 0] - cx, p[:, 1] - cy
    u = dx * np.cos(t) + dy * np.sin(t)
    v = -dx * np.sin(t) + dy * np.cos(t)
    rho = np.sqrt((u / a) ** 2 + (v / b) ** 2)
    return (rho - 1.0) * (a + b) / 2


def _fit(p: np.ndarray):
    (cx, cy), (w, h), ang = cv2.fitEllipse(p.astype(np.float32))
    return cx, cy, w / 2, h / 2, ang


def _plausible(a: float, b: float, r_hint: float | None, max_aspect: float = 1.6, tol: tuple[float, float] = (0.5, 1.8)) -> bool:
    if a <= 0 or b <= 0 or max(a, b) / min(a, b) > max_aspect:
        return False
    return r_hint is None or (tol[0] * r_hint < (a + b) / 2 < tol[1] * r_hint)


def fit_ellipse_ransac(points: np.ndarray, inlier_px: float = 0.6, iters: int = 200, min_inliers: int = 20,
                       radius_hint: float | None = None, min_arc: float = 0.6,
                       max_aspect: float = 1.6, radius_tol: tuple[float, float] = (0.5, 1.8)) -> EllipseFit:
    """يرفع ValueError إن لم يوجد نموذج بما يكفي من المقبولين (لا تخمين)."""
    p = np.asarray(points, np.float64)
    n = len(p)
    if n < max(min_inliers, 6):
        raise ValueError(f"too few points ({n})")
    rng = np.random.default_rng(SEED)
    best, best_score = None, -1.0
    for _ in range(iters):
        idx = rng.choice(n, 6, replace=False)
        try:
            cx, cy, a, b, ang = _fit(p[idx])
        except cv2.error:
            continue
        if not _plausible(a, b, radius_hint, max_aspect, radius_tol):
            continue
        res = np.abs(residual(p, cx, cy, a, b, ang))
        inl = res < inlier_px
        score = float(inl.sum()) - 0.01 * float(res[inl].sum())      # عدد المقبولين أولاً ثم الانضغاط
        if inl.sum() >= min_inliers and score > best_score:
            best, best_score = inl, score
    if best is None:
        raise ValueError("no consistent ellipse")
    keep = best
    for _ in range(3):                                            # تنقيح على المقبولين
        cx, cy, a, b, ang = _fit(p[keep])
        keep2 = np.abs(residual(p, cx, cy, a, b, ang)) < inlier_px
        if keep2.sum() < min_inliers:
            break
        keep = keep2
    cx, cy, a, b, ang = _fit(p[keep])
    if not _plausible(a, b, radius_hint, max_aspect, radius_tol):
        # إعادة المطابقة على المقبولين قد تنتج بيضاوياً مستطيلاً أو بحجم خاطئ من قوس قصير (ظهر في صور أقنعة التحقق: 12 إلى 36 نصف قطر لعين واحدة).
        raise ValueError(f"refitted ellipse violates shape/size constraints (axes {a:.1f},{b:.1f})")
    res = residual(p[keep], cx, cy, a, b, ang)
    cov = arc_coverage(p[keep], cx, cy)
    if cov < min_arc:      # قوس قصير يجعل المركز غير محدد جيداً: نرفض بدل أن نعطي رقماً (مبدأ «غير حاسم»)
        raise ValueError(f"inlier arc covers only {cov:.2f} of the boundary (< {min_arc})")
    return EllipseFit((float(cx), float(cy)), (float(a), float(b)), float(ang), n, int(keep.sum()),
                      float(np.sqrt(np.mean(res ** 2))), cov)


def arc_coverage(p: np.ndarray, cx: float, cy: float) -> float:
    th = np.sort(np.arctan2(p[:, 1] - cy, p[:, 0] - cx))
    gaps = np.diff(np.concatenate([th, [th[0] + 2 * np.pi]]))
    return float(1.0 - gaps.max() / (2 * np.pi))
