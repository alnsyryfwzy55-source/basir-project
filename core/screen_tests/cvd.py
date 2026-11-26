"""محاكاة عمى الألوان (Machado et al. 2009، شدة 1.0، في فضاء RGB الخطي) وفروق الألوان CIELAB: للتحقق من تصميم لوحات رؤية الألوان.

لا تُستعمل لتشخيص أحد؛ تُستعمل لضمان أن ألوان الشكل والخلفية متمايزة لصاحب الرؤية الطبيعية ومتقاربة لمن يعاني عمى الأحمر أو الأخضر.
"""
from __future__ import annotations

import numpy as np

MATRICES = {
    "protan": np.array([[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]]),
    "deutan": np.array([[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]]),
    "tritan": np.array([[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]]),
}
_M_RGB2XYZ = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
_WHITE = np.array([0.95047, 1.0, 1.08883])


def srgb_to_linear(c: np.ndarray) -> np.ndarray:
    c = np.asarray(c, float) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c: np.ndarray) -> np.ndarray:
    c = np.clip(c, 0, 1)
    return 255.0 * np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def simulate(rgb: np.ndarray, kind: str) -> np.ndarray:
    """rgb: (...,3) بقيم 0..255 (sRGB). يرجع اللون كما يراه من يعاني kind."""
    lin = srgb_to_linear(rgb)
    return linear_to_srgb(lin @ MATRICES[kind].T)


def rgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    xyz = (srgb_to_linear(rgb) @ _M_RGB2XYZ.T) / _WHITE
    f = np.where(xyz > 216 / 24389, np.cbrt(xyz), (24389 / 27 * xyz + 16) / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def delta_e(rgb1: np.ndarray, rgb2: np.ndarray) -> float:
    return float(np.linalg.norm(rgb_to_lab(np.asarray(rgb1, float)) - rgb_to_lab(np.asarray(rgb2, float))))


def chroma_delta(rgb1, rgb2) -> float:
    """فرق اللون بإهمال الإضاءة (a*, b* فقط): هو ما يعتمد عليه التمييز حين تتساوى الإضاءة."""
    a, b = rgb_to_lab(np.asarray(rgb1, float)), rgb_to_lab(np.asarray(rgb2, float))
    return float(np.linalg.norm(a[..., 1:] - b[..., 1:]))
