"""مولّد هدف عين اصطناعي بحقيقة مرجعية معروفة (المرحلة 0: اختبار القياس الكلاسيكي للحوف واللمعة).

ليس بديلاً عن عين مطبوعة أو نموذج عين حقيقي: يختبر منطق القياس فقط (دقة دون البكسل، متانة الضجيج)،
ولا يُستعمل دليلاً على بوابة الالتقاط. الرسم بتنعيم فائق (supersampling) لتكون حواف الدائرة دون البكسل.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class EyeSpec:
    limbus_center: tuple[float, float]       # بكسل
    limbus_axes: tuple[float, float]         # نصف المحورين (a, b)
    limbus_angle_deg: float = 0.0
    glint_center: tuple[float, float] = (0.0, 0.0)
    glint_sigma: float = 2.2                 # بكسل
    sclera: float = 205.0
    iris: float = 70.0
    pupil: float = 25.0
    pupil_ratio: float = 0.38
    glint_peak: float = 255.0


def render(spec: EyeSpec, shape=(480, 640), ss: int = 4, noise_sigma: float = 0.0, blur_sigma: float = 0.0,
           rng: np.random.Generator | None = None) -> np.ndarray:
    h, w = shape
    big = np.full((h * ss, w * ss), spec.sclera, np.float32)
    cx, cy = spec.limbus_center[0] * ss + (ss - 1) / 2, spec.limbus_center[1] * ss + (ss - 1) / 2
    a, b = spec.limbus_axes[0] * ss, spec.limbus_axes[1] * ss
    cv2.ellipse(big, ((cx, cy), (2 * a, 2 * b), spec.limbus_angle_deg), spec.iris, -1, lineType=cv2.LINE_8)
    cv2.ellipse(big, ((cx, cy), (2 * a * spec.pupil_ratio, 2 * b * spec.pupil_ratio), spec.limbus_angle_deg),
                spec.pupil, -1, lineType=cv2.LINE_8)
    img = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
    if blur_sigma > 0:
        img = cv2.GaussianBlur(img, (0, 0), blur_sigma)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    gx, gy = spec.glint_center
    g = np.exp(-((xx - gx) ** 2 + (yy - gy) ** 2) / (2 * spec.glint_sigma ** 2))
    img = img + (spec.glint_peak - img) * g
    if noise_sigma > 0:
        rng = rng or np.random.default_rng(0)
        img = img + rng.normal(0, noise_sigma, img.shape).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8)
