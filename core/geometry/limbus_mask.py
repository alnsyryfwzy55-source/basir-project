"""مطابقة الحوف من الجزء المرئي في قناع التقسيم (FR-08 ← FR-09). تعالج مشكلة الجفن التي عجزت عنها الأشعة الكلاسيكية.

الفكرة: حدّ القزحية الحقيقي (الحوف) هو الحدّ الذي يجاور **الصلبة**؛ أما حدّها مع الجفن أو الخلفية فمحجوب بالجفن وليس الحوف.
نأخذ نقاط حدّ أكبر مكوّن من القزحية التي تجاور الصلبة ولا تجاور جفناً أو خلفية، ونصحّحها نصف بكسل نحو الخارج (حدّ القناع يمر بمركز
أقصى بكسل داخلي)، ثم نطابق بيضاوياً مقاوماً مع قيد حجم الحوف المتوقع، ونرفض القياس إن قلّ الغطاء القوسي عن حدّ أدنى.
هذا قياس بدقة حدّ القناع؛ التنقيح دون البكسل على الصورة الأصلية خطوة لاحقة (يقتصر القياس النهائي على الإطار الأصلي، قاعدة 11).
"""
from __future__ import annotations

import cv2
import numpy as np

from core.geometry.ellipse import arc_coverage, fit_ellipse_ransac
from core.geometry.eye_target import LIMBUS_MAX_ASPECT, LIMBUS_RADIUS_TOL, Limbus, MeasureError
from core.perception.postprocess import IRIS, LID, SCLERA, keep_largest

LIMBUS_MIN_ARC = 0.45         # مبدئي، من تحقق Periorbital: غطاء قوسي < 0.45 أعطى وسيط خطأ 7.7 بكسل (تقرير التشغيل 3)؛ يُعاير على بيانات الهاتف
HALF_PIXEL_SHIFT = 0.5


def _resolution_params(boundary_px: int) -> tuple[int, int]:
    """(هامش الجوار بالبكسل، أقل عدد نقاط) بحسب محيط القزحية المرئي. الثوابت القديمة (3 و30) صُمّمت لقزحية نحو 58 بكسل (CFD) وتفشل مع قزحية 20 بكسل
    (تشخيص التشغيل الخارجي: 90% رفض في CelebAMask-HQ، كلها «نقاط قليلة»). القزحية الكبيرة (محيط ≥ 150) تبقى بالقيم القديمة تماماً."""
    if boundary_px >= 150:
        return 3, 30
    if boundary_px >= 100:
        return 2, 20
    return 1, max(10, int(round(0.15 * boundary_px)))


def limbus_points(labels: np.ndarray, near: int | None = None) -> np.ndarray:
    iris = keep_largest(labels == IRIS)
    if iris.sum() < 100:
        raise MeasureError("iris mask too small")
    u8 = iris.astype(np.uint8)
    boundary = iris & ~(cv2.erode(u8, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0)
    adaptive_near, min_pts = _resolution_params(int(boundary.sum()))
    near = adaptive_near if near is None else near
    k = np.ones((2 * near + 1, 2 * near + 1), np.uint8)
    near_sclera = cv2.dilate((labels == SCLERA).astype(np.uint8), k) > 0
    near_other = cv2.dilate(((labels == LID) | (labels == 0)).astype(np.uint8), k) > 0
    sel = boundary & near_sclera & ~near_other
    ys, xs = np.nonzero(sel)
    if len(xs) < min_pts:
        raise MeasureError(f"only {len(xs)} limbus-facing boundary points visible")
    # الناظم الخارجي من تدرّج القناع المنعَّم، ثم إزاحة نصف بكسل نحو الخارج
    g = cv2.GaussianBlur(u8.astype(np.float32), (0, 0), 1.5)
    gx, gy = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    n = -np.stack([gx[ys, xs], gy[ys, xs]], 1)
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    return np.stack([xs, ys], 1).astype(np.float64) + HALF_PIXEL_SHIFT * n


def _fit_circle(p: np.ndarray, inlier_px: float = 1.0) -> tuple[float, float, float, np.ndarray]:
    """دائرة جبرية (Kåsa) مع تقليم متكرر للشاذ. القوس القصير يجعل مطابقة القطع الناقص (5 معاملات) سيئة الشرط فيخرج مستطيلاً؛ القزحية شبه دائرية
    في النظرة الأمامية، فالدائرة (3 معاملات) أكثر ثباتاً عندها."""
    keep = np.ones(len(p), bool)
    for _ in range(4):
        q = p[keep]
        A = np.c_[2 * q[:, 0], 2 * q[:, 1], np.ones(len(q))]
        sol, *_ = np.linalg.lstsq(A, (q ** 2).sum(1), rcond=None)
        cx, cy = sol[0], sol[1]
        r = float(np.sqrt(max(sol[2] + cx ** 2 + cy ** 2, 1e-9)))
        res = np.abs(np.hypot(p[:, 0] - cx, p[:, 1] - cy) - r)
        new = res < inlier_px
        if new.sum() < 8 or new.sum() == keep.sum():
            break
        keep = new
    return float(cx), float(cy), r, keep


def fit_limbus_from_labels(labels: np.ndarray, expected_radius_px: float | None = None, min_arc: float = LIMBUS_MIN_ARC,
                           circle_fallback: bool = True) -> Limbus:
    pts = limbus_points(labels)
    try:
        e = fit_ellipse_ransac(pts, inlier_px=1.0, radius_hint=expected_radius_px, min_arc=min_arc, max_aspect=LIMBUS_MAX_ASPECT,
                               radius_tol=LIMBUS_RADIUS_TOL if expected_radius_px else (0.5, 1.8), min_inliers=30 if len(pts) >= 50 else max(8, int(0.6 * len(pts))))
    except ValueError as err:
        if not (circle_fallback and str(err).startswith("refitted ellipse violates")):
            raise MeasureError(str(err)) from err
        cx, cy, r, keep = _fit_circle(pts)                                   # ADR-28: قوس قصير ← دائرة بدل رفض (يُبلَّغ في النتيجة بأنها دائرة)
        if expected_radius_px is not None and not (LIMBUS_RADIUS_TOL[0] * expected_radius_px < r < LIMBUS_RADIUS_TOL[1] * expected_radius_px):
            raise MeasureError(f"circle fallback radius {r:.1f}px outside the expected range") from err
        cov = arc_coverage(pts[keep], cx, cy)
        if keep.sum() < 8 or cov < min_arc:
            raise MeasureError(f"circle fallback arc covers only {cov:.2f} (< {min_arc})") from err
        rms = float(np.sqrt(np.mean((np.hypot(pts[keep, 0] - cx, pts[keep, 1] - cy) - r) ** 2)))
        return Limbus((cx, cy), (r, r), 0.0, len(pts), int(keep.sum()), rms, cov)
    return Limbus(e.center, e.axes, e.angle_deg, e.n_points, e.n_inliers, e.rms_px, e.arc_coverage)
