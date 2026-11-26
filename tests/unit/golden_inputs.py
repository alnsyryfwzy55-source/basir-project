"""مدخلات حتمية (بذرة ثابتة) تمر بكل وحدات المرحلة 0 وتخرج أرقاماً تُقارَن بالملف الذهبي."""
import cv2
import numpy as np

from bench.noise_floor import analyze_centers
from core.calibration.sticker import detect_sticker
from core.quality.frame_quality import assess_frame


def _image(seed=11):
    rng = np.random.default_rng(seed)
    img = np.full((480, 640), 200, np.uint8)
    cv2.circle(img, (321, 241), 60, 40, -1, lineType=cv2.LINE_AA)
    img = np.clip(img.astype(float) + rng.normal(0, 2.0, img.shape), 0, 255).astype(np.uint8)
    return img


def compute():
    img = _image()
    s = detect_sticker(img, 10.0)
    q = assess_frame(img)
    rng = np.random.default_rng(5)
    r = analyze_centers(rng.normal(0, 0.3, (3600, 2)), 3600, 60.0, 22.0)
    return {
        "sticker": {"cx": round(s.center[0], 6), "cy": round(s.center[1], 6), "px_per_mm": round(s.px_per_mm, 6)},
        "quality": {"ok": q.ok, "sharpness": round(q.sharpness, 4), "mean_luma": round(q.mean_luma, 4)},
        "noise": {"window_std_mm": round(r.window_radial_std_mm, 9), "upper95_mm": round(r.window_radial_std_upper95_mm, 9),
                  "passed": r.passed},
    }
