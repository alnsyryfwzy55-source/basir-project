"""رسم Landolt C بدقة دون بكسل: أخذ عينات فائقة ومتوسط الإضاءة الخطية ثم ترميز sRGB (لا تدرّج مشوَّه بالجاما)."""
from __future__ import annotations

import numpy as np

ORIENTATIONS = {"right": 0.0, "down": 90.0, "left": 180.0, "up": 270.0}     # اتجاه الفتحة؛ y لأسفل الصورة
_SS = 8


def _srgb(lin: np.ndarray) -> np.ndarray:
    return np.where(lin <= 0.0031308, 12.92 * lin, 1.055 * np.power(np.clip(lin, 0, 1), 1 / 2.4) - 0.055)


def landolt_c(stroke_px: float, orientation: str, margin_px: int = 4) -> np.ndarray:
    """صورة رمادية uint8: حبر أسود على خلفية بيضاء. المركز في منتصف الصورة تماماً."""
    if stroke_px <= 0:
        raise ValueError("stroke_px must be positive")
    n = int(np.ceil(5.0 * stroke_px)) + 2 * margin_px
    n += n % 2
    ax = (np.arange(n * _SS) + 0.5) / _SS - n / 2.0
    X, Y = np.meshgrid(ax, ax)
    r = np.hypot(X, Y) / stroke_px
    ring = (r <= 2.5) & (r >= 1.5)
    th = np.radians(ORIENTATIONS[orientation])
    along = (X * np.cos(th) + Y * np.sin(th)) / stroke_px
    perp = (-X * np.sin(th) + Y * np.cos(th)) / stroke_px
    gap = (along > 0) & (np.abs(perp) <= 0.5)
    ink = (ring & ~gap).astype(float)
    cov = ink.reshape(n, _SS, n, _SS).mean(axis=(1, 3))                         # نسبة تغطية الحبر لكل بكسل
    lum = 1.0 - cov                                                             # إضاءة خطية (حبر 0، خلفية 1)
    return np.round(255.0 * _srgb(lum)).astype(np.uint8)
