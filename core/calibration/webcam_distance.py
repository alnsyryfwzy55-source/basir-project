"""المسافة من الكاميرا إلى الوجه من قطر القزحية بالبكسل (للمنزل، بلا شريط قياس). ADR-25.

d = f_px × قطر القزحية الحقيقي ÷ قطره بالبكسل، f_px = (عرض الصورة/2) ÷ tan(نصف الزاوية الأفقية). قطر القزحية الأفقي ≈ 11.7 ملم ±0.5 بين الناس (نحو 4%).
المصدر المنشور: MediaPipe Iris (Google): خطأ نسبي وسطي 4.3% وأقل من 10% حتى متر مترين، **مع بُعد بؤري معروف**. ويلات الحاسوب لا تعرِّف بعدها البؤري للمتصفح،
فنفترض زاوية افتراضية (عدم يقين 10%) أو نعاير مرة واحدة بمسافة معروفة (calibrate_f). بكسل القزحية الصغير يحدّ المدى: دون 8 بكسل (نحو 1.4 م عند عرض 1280) يضعف التقدير.
"""
from __future__ import annotations

import math

import numpy as np

IRIS_MM = 11.7
IRIS_REL_SD = 0.5 / 11.7
DEFAULT_HFOV_DEG = 70.0
HFOV_REL_SD = 0.10
CALIBRATED_REL_SD = 0.02
MIN_IRIS_PX = 8.0
PIXEL_NOISE = 0.7


def focal_px(image_w: float, hfov_deg: float) -> float:
    return (image_w / 2.0) / math.tan(math.radians(hfov_deg) / 2.0)


def calibrate_f(iris_px_samples, true_distance_mm: float, iris_mm: float = IRIS_MM) -> float:
    """بعد بؤري (بكسل) من قياس واحد بمسافة معروفة، لإلغاء عدم يقين زاوية الكاميرا."""
    return float(np.median(iris_px_samples)) * true_distance_mm / iris_mm


def estimate(iris_px_samples, image_w: float, hfov_deg: float | None = None, f_px: float | None = None, iris_mm: float = IRIS_MM) -> dict:
    s = np.asarray([x for x in iris_px_samples if x and x > 0], float)
    if len(s) < 5:
        return {"ok": False, "reason": "too few iris measurements"}
    ipx = float(np.median(s))
    if ipx < MIN_IRIS_PX:
        return {"ok": False, "reason": f"iris too small in the image ({ipx:.1f} px < {MIN_IRIS_PX}): move closer or use a higher-resolution camera"}
    calibrated = f_px is not None
    f = f_px if calibrated else focal_px(image_w, hfov_deg or DEFAULT_HFOV_DEG)
    d = f * iris_mm / ipx
    rel = math.sqrt(IRIS_REL_SD ** 2 + (CALIBRATED_REL_SD if calibrated else HFOV_REL_SD) ** 2 + (PIXEL_NOISE / ipx / math.sqrt(len(s))) ** 2)
    return {"ok": True, "distance_mm": float(d), "rel_unc": float(rel), "iris_px": ipx, "calibrated": calibrated}


def max_reliable_distance_mm(image_w: float, hfov_deg: float = DEFAULT_HFOV_DEG, iris_mm: float = IRIS_MM) -> float:
    return focal_px(image_w, hfov_deg) * iris_mm / MIN_IRIS_PX
