"""فلتر جودة الإطار (FR-04, FR-06): الضبابية والتعريض. الرمش يُضاف في المرحلة 1 بعد التقسيم.

العتبات تُقرأ من ملف الإعدادات، لا من الكود (قاعدة 14).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class QualityConfig:
    min_sharpness: float = 50.0      # تباين لابلاس الأدنى (مبدئي، يُعاير في المرحلة 0)
    max_clipped_fraction: float = 0.02  # أقصى نسبة بكسلات مشبعة
    min_mean_luma: float = 40.0
    max_mean_luma: float = 215.0


@dataclass(frozen=True)
class FrameQuality:
    ok: bool
    sharpness: float
    mean_luma: float
    clipped_fraction: float
    reasons: tuple[str, ...]


def assess_frame(gray: np.ndarray, cfg: QualityConfig = QualityConfig()) -> FrameQuality:
    if gray.ndim != 2:
        raise ValueError("expected a single-channel image")
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean = float(gray.mean())
    clipped = float(np.mean(gray >= 250))
    reasons = []
    if sharp < cfg.min_sharpness:
        reasons.append("blur")
    if clipped > cfg.max_clipped_fraction:
        reasons.append("overexposed_clipping")
    if mean < cfg.min_mean_luma:
        reasons.append("too_dark")
    if mean > cfg.max_mean_luma:
        reasons.append("too_bright")
    return FrameQuality(not reasons, sharp, mean, clipped, tuple(reasons))
