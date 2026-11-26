"""كشف ملصق المعايرة الدائري وحساب بكسل/ملم (FR-07, ADR-09).

الملصق دائرة غير لامعة بقطر معروف. المركز والقطر يُقدَّران بمطابقة بيضاوية على الحافة
بدقة أصغر من البكسل. الملصق يُصوَّر مواجهاً للكاميرا فيُقبل أن يكون شبه دائري فقط:
نسبة المحورين أقل من max_axis_ratio، وإلا يُرفض الإطار.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(frozen=True)
class StickerResult:
    center: tuple[float, float]
    diameter_px: float
    axis_ratio: float
    px_per_mm: float


def detect_sticker(
    gray: np.ndarray,
    diameter_mm: float,
    *,
    min_diameter_px: float = 40.0,
    max_axis_ratio: float = 1.08,
    dark_target: bool = True,
) -> StickerResult | None:
    """يرجع None إذا لم يجد ملصقاً مقبولاً (لا تخمين)."""
    if gray.ndim != 2:
        raise ValueError("expected a single-channel image")
    blur = cv2.GaussianBlur(gray, (5, 5), 0)
    flag = cv2.THRESH_BINARY_INV if dark_target else cv2.THRESH_BINARY
    _, mask = cv2.threshold(blur, 0, 255, flag | cv2.THRESH_OTSU)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    best = None
    for c in contours:
        if len(c) < 30:
            continue
        area = cv2.contourArea(c)
        per = cv2.arcLength(c, True)
        if per == 0:
            continue
        circularity = 4 * np.pi * area / (per * per)
        if circularity < 0.85:
            continue
        (cx, cy), (w, h), _ = cv2.fitEllipse(c)
        major, minor = max(w, h), min(w, h)
        if minor < min_diameter_px:
            continue
        ratio = major / minor
        if ratio > max_axis_ratio:
            continue
        if best is None or area > best[0]:
            best = (area, cx, cy, major, minor, ratio)
    if best is None:
        return None
    _, cx, cy, major, minor, ratio = best
    d_px = float(np.sqrt(major * minor))
    return StickerResult((float(cx), float(cy)), d_px, float(ratio), d_px / diameter_mm)


def sticker_scale(gray: np.ndarray, diameter_mm: float, plausible_px_per_mm: tuple[float, float] = (12.0, 100.0)) -> StickerResult | None:
    """مقياس من ملصق في صورة ثابتة: أكبر دائرة داكنة شبه كاملة ومعقولة المقياس (12 إلى 100 بكسل/ملم لمقرّب العين)، وإلا None.

    ملاحظة هندسية: الملصق على الجبهة وحدقة العين على عمق مختلف؛ عند مسافة قصيرة (نحو 15 سم) يعني فرق عمق 1 سم نحو 7% في المقياس.
    فلا يُستعمل وحده دون مقارنته بمقياس القزحية (يُبلَّغ الفرق).
    """
    lo, hi = plausible_px_per_mm
    r = detect_sticker(gray, diameter_mm, min_diameter_px=lo * diameter_mm)
    if r is None or not (lo <= r.px_per_mm <= hi):
        return None
    return r
