"""تنقيح مركز الحوف دون البكسل على الإطار الأصلي انطلاقاً من مطابقة القناع (FR-09، قاعدة 11: القياس النهائي على الأصل).

القناع يعطي موضع الحوف بدقة بكسل صحيح (وأخطاء تقسيم). هنا يُبحث عن أقصى تدرّج للشدة على مقطع عمودي قصير (±search بكسل) عند كل نقطة حوف مرئية
(من limbus_points فقط، فلا تدخل حافة الجفن)، بقمة مكافئة دون البكسل، ثم تُطابَق بيضاوياً مقاوماً مع قيد حجم وشكل حول مطابقة القناع.
الاتجاه: داخل الحوف أغمق من الصلبة (قزحية داكنة). القزحيات الفاتحة (تباين ضعيف) تُرفض بدل التخمين.
"""
from __future__ import annotations

import cv2
import numpy as np
from scipy.optimize import least_squares

from core.geometry.ellipse import fit_ellipse_ransac, residual
from core.geometry.eye_target import LIMBUS_MAX_ASPECT, Limbus, MeasureError
from core.geometry.limbus_mask import limbus_points

REFINE_SEARCH_PX = 3.0
MIN_EDGE_CONTRAST = 12.0         # أدنى فرق شدة داخل نافذة المقطع (مبدئي، يُعاير على بيانات الهاتف)
MIN_REFINED_FRACTION = 0.5       # أقل نسبة من نقاط الحوف التي وُجدت لها حافة


def refine_limbus(gray: np.ndarray, labels: np.ndarray, limbus0: Limbus, search: float = REFINE_SEARCH_PX, fixed_axes: bool = False) -> Limbus:
    if gray.ndim != 2:
        raise ValueError("expected a single-channel image")
    pts0 = limbus_points(labels)
    cx, cy = limbus0.center
    img = cv2.GaussianBlur(gray.astype(np.float32), (0, 0), 1.0)
    d = pts0 - np.array([cx, cy])
    nrm = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-9)       # الاتجاه الشعاعي للخارج
    offs = np.arange(-search, search + 1e-9, 0.25, dtype=np.float32)
    out, tried = [], 0
    for p, n in zip(pts0, nrm):
        xs, ys = p[0] + offs * n[0], p[1] + offs * n[1]
        prof = cv2.remap(img, xs.astype(np.float32).reshape(1, -1), ys.astype(np.float32).reshape(1, -1), cv2.INTER_LINEAR,
                         borderMode=cv2.BORDER_REPLICATE).ravel()
        tried += 1
        if prof.max() - prof.min() < MIN_EDGE_CONTRAST:
            continue
        g = np.gradient(prof)
        k = int(np.argmax(g))                                                   # خارجاً: من الأغمق (قزحية) إلى الأفتح (صلبة)
        if k <= 0 or k >= len(offs) - 1 or g[k] <= 0:
            continue
        y0, y1, y2 = g[k - 1], g[k], g[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.0 if den == 0 else 0.5 * (y0 - y2) / den
        t = offs[k] + float(np.clip(off, -0.5, 0.5)) * 0.25
        out.append((p[0] + t * n[0], p[1] + t * n[1]))
    if tried == 0 or len(out) < max(30, MIN_REFINED_FRACTION * tried):
        raise MeasureError(f"edges found for only {len(out)} of {tried} limbus points (low contrast?)")
    r0 = float(np.mean(limbus0.axes))
    if fixed_axes:
        # مطابقة المركز (ومقياس صغير ±5%) فقط بمحاور القناع وزاويته: مع أقواس جانبية قصيرة (الجفن يغطي الأعلى والأسفل) تتأرجح مطابقة بيضاوي حر رأسياً
        # بعدة بكسلات، أما المحاور المثبَّتة فتحدّد المركز أفقياً بدقة وتقلّص التأرجح الرأسي (انظر reports/stage1_photo_demo.md).
        P = np.array(out, np.float64)
        a0, b0 = limbus0.axes
        fit = least_squares(lambda q: residual(P, q[0], q[1], a0 * q[2], b0 * q[2], limbus0.angle_deg), [cx, cy, 1.0], loss="soft_l1", f_scale=1.0,
                            bounds=([-np.inf, -np.inf, 0.95], [np.inf, np.inf, 1.05]))
        q = fit.x
        res = residual(P, q[0], q[1], a0 * q[2], b0 * q[2], limbus0.angle_deg)
        tol = max(1.5, 0.015 * float(np.mean(limbus0.axes)))               # ضجيج الحافة نحو 0.8% من نصف القطر على صور الهاتف عالية الدقة
        n_in = int((np.abs(res) <= tol).sum())
        if n_in < max(30, 0.5 * len(P)):
            raise MeasureError(f"fixed-axes limbus fit explains only {n_in} of {len(P)} edge points")
        return Limbus((float(q[0]), float(q[1])), (float(a0 * q[2]), float(b0 * q[2])), float(limbus0.angle_deg), len(P), n_in, float(np.sqrt(np.mean(res ** 2))), limbus0.arc_coverage)
    try:
        e = fit_ellipse_ransac(np.array(out, np.float64), inlier_px=0.7, radius_hint=r0, min_arc=0.3, max_aspect=LIMBUS_MAX_ASPECT,
                               radius_tol=(0.9, 1.1), min_inliers=30)
    except ValueError as err:
        raise MeasureError(str(err)) from err
    return Limbus(e.center, e.axes, e.angle_deg, e.n_points, e.n_inliers, e.rms_px, e.arc_coverage)
