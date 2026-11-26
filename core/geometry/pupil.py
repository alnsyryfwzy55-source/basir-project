"""قطر الحدقة وشكلها من الإطار الأصلي (FR-16): حافة الحدقة بأقصى تدرّج شعاعي داخل الحوف، ثم مطابقة بيضاوية مقاومة، بعد حجب اللمعة.

المدخل BGR يُقرأ من قناته الحمراء (الحدقة الداكنة تنفصل عن قزحية بنية أوضح فيها منها في الرمادي). القياس هندسي على الصورة الأصلية (قاعدة 11) لا من قناع تقسيم (مجموعة Periorbital تدمج القزحية والحدقة). الحدقة أغمق من القزحية: نبحث عن الانتقال
من الأغمق (داخلاً) إلى الأفتح (خارجاً). في القزحيات الداكنة جداً التباين ضعيف بالضوء المرئي (ADR-07): إن كان التباين دون العتبة تُرفض العين بسبب مكتوب.
القطر المقيس **ظاهر عبر القرنية** (يكبّر الانكسار الحدقة الحقيقية نحو 13%)؛ لا تصحيح هنا ويُبلَّغ كما هو. مقارنة الحدقتين بالنسبة لا تتأثر بالمعامل المشترك.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from core.geometry.ellipse import fit_ellipse_ransac
from core.geometry.eye_target import MeasureError

N_RAYS = 180
R_MIN_FRAC, R_MAX_FRAC = 0.10, 0.80        # نطاق البحث من نصف قطر الحوف
MIN_EDGE_CONTRAST = 6.0                      # أدنى فرق شدة عبر الحافة (مبدئي)
MIN_VALID_RAYS_FRAC = 0.45


@dataclass(frozen=True)
class PupilFit:
    center: tuple
    axes: tuple                 # نصف المحورين بالبكسل
    angle_deg: float
    diameter_px: float          # 2 × متوسط نصفي المحورين
    n_rays: int
    median_contrast: float


def _mask_glint(gray: np.ndarray, glint, radius_px: float) -> np.ndarray:
    img = gray.copy()
    if glint is None:
        return img
    g = (int(round(glint[0])), int(round(glint[1])))
    yy, xx = np.mgrid[0:gray.shape[0], 0:gray.shape[1]]
    near = (xx - g[0]) ** 2 + (yy - g[1]) ** 2 <= (radius_px * 3) ** 2
    bright = near & (gray.astype(np.float32) > np.percentile(gray[near], 70) + 0.35 * (255 - np.percentile(gray[near], 70)))
    bright = cv2.dilate(bright.astype(np.uint8), np.ones((5, 5), np.uint8), iterations=2)
    return cv2.inpaint(img, bright, max(3, int(radius_px)), cv2.INPAINT_TELEA)


def fit_pupil(gray: np.ndarray, limbus_center, limbus_axes, glint=None, glint_radius_px: float = 8.0) -> PupilFit:
    if gray.ndim == 3:                                              # BGR: القناة الحمراء (الميلانين يعكس الأحمر أكثر فيتحسن تباين الحدقة في القزحيات البنية)
        gray = np.ascontiguousarray(gray[..., 2])
    if gray.ndim != 2:
        raise ValueError("expected a gray or BGR image")
    R = float(np.mean(limbus_axes))
    img = cv2.GaussianBlur(_mask_glint(gray, glint, glint_radius_px).astype(np.float32), (0, 0), max(1.0, R / 90.0))
    c0 = np.array(limbus_center, float)
    for _ in range(2):                                              # مرتان: المركز الأول من الحوف ثم من الحدقة المطابَقة
        rs = np.arange(R_MIN_FRAC * R, R_MAX_FRAC * R, 0.5)
        pts, contrasts = [], []
        for ang in np.linspace(0, 2 * np.pi, N_RAYS, endpoint=False):
            xs, ys = c0[0] + rs * np.cos(ang), c0[1] + rs * np.sin(ang)
            prof = cv2.remap(img, xs.astype(np.float32).reshape(1, -1), ys.astype(np.float32).reshape(1, -1), cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REPLICATE).ravel()
            g = np.gradient(prof)
            k = int(np.argmax(g))
            if k < 3 or k > len(rs) - 4 or g[k] <= 0:
                continue
            lo, hi = prof[max(k - 6, 0):k].min(), prof[k:min(k + 7, len(prof))].max()
            if hi - lo < MIN_EDGE_CONTRAST:
                continue
            y0, y1, y2 = g[k - 1], g[k], g[k + 1]
            den = y0 - 2 * y1 + y2
            off = 0.0 if den == 0 else float(np.clip(0.5 * (y0 - y2) / den, -0.5, 0.5))
            r = rs[k] + off * 0.5
            pts.append((c0[0] + r * np.cos(ang), c0[1] + r * np.sin(ang))); contrasts.append(hi - lo)
        if len(pts) < MIN_VALID_RAYS_FRAC * N_RAYS:
            raise MeasureError(f"pupil edge found on only {len(pts)} of {N_RAYS} rays (low contrast: dark iris?)")
        rad = np.median(np.hypot(np.array(pts)[:, 0] - c0[0], np.array(pts)[:, 1] - c0[1]))
        try:
            e = fit_ellipse_ransac(np.array(pts), inlier_px=max(0.7, 0.05 * float(rad)), radius_hint=float(rad), min_arc=0.5, max_aspect=1.35,
                                   radius_tol=(0.7, 1.4), min_inliers=int(0.3 * N_RAYS))
        except ValueError as err:
            raise MeasureError(f"pupil ellipse: {err}") from err
        c0 = np.array(e.center)
    d = 2 * float(np.mean(e.axes))
    if not (0.12 * R * 2 <= d <= 0.85 * R * 2):
        raise MeasureError(f"pupil diameter {d:.1f}px outside the plausible range relative to the limbus ({2 * R:.0f}px)")
    return PupilFit(tuple(e.center), tuple(e.axes), float(e.angle_deg), d, len(pts), float(np.median(contrasts)))
