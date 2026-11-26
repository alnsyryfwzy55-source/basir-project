"""هندسة رموز حدة البصر على شاشة الحاسوب (مسار حدة البصر، ADR-22).

حلقة Landolt C: القطر الخارجي 5 وحدات، الداخلي 3، وعرض الفتحة وحدة واحدة؛ الوحدة (stroke) تقابل **دقيقة قوس واحدة عند logMAR = 0** (6/6)،
فتكون وحدة logMAR العامة: stroke_arcmin = 10^logMAR. الحجم بالملم = 2·المسافة·tan(زاوية/2).
القاعدة: لا يُعرض رمز لا تُرسم فتحته بثلاثة بكسلات على الأقل (`MIN_GAP_PX`)؛ تحته يكون القياس «أفضل من الحد» لا رقماً.
"""
from __future__ import annotations

import math

ARCMIN = math.radians(1.0 / 60.0)
MIN_GAP_PX = 3.0
CARD_WIDTH_MM = 85.60                       # بطاقة ISO/IEC 7810 ID-1 (معيار عالمي) لمعايرة الشاشة


def stroke_mm(logmar: float, distance_mm: float) -> float:
    return 2.0 * distance_mm * math.tan(ARCMIN * 10.0 ** logmar / 2.0)


def stroke_px(logmar: float, distance_mm: float, px_per_mm: float) -> float:
    if distance_mm <= 0 or px_per_mm <= 0:
        raise ValueError("distance and px_per_mm must be positive")
    return stroke_mm(logmar, distance_mm) * px_per_mm


def logmar_from_stroke_px(px: float, distance_mm: float, px_per_mm: float) -> float:
    return math.log10(2.0 * math.atan(px / px_per_mm / (2.0 * distance_mm)) / ARCMIN)


def measurable_range(distance_mm: float, px_per_mm: float, screen_px: tuple[int, int] | None = None, min_gap_px: float = MIN_GAP_PX) -> tuple[float, float]:
    """(أدنى logMAR يُرسم بأمان، أعلى logMAR يتسع في الشاشة). الرمز كله 5 وحدات؛ يجب أن يتسع في 70% من أقصر بُعد."""
    lo = logmar_from_stroke_px(min_gap_px, distance_mm, px_per_mm)
    hi = 1.3
    if screen_px:
        max_px = 0.7 * min(screen_px) / 5.0
        hi = min(hi, logmar_from_stroke_px(max_px, distance_mm, px_per_mm))
    return round(lo, 3), round(hi, 3)


def px_per_mm_from_card(card_width_px: float) -> float:
    if card_width_px <= 0:
        raise ValueError("card width must be positive")
    return card_width_px / CARD_WIDTH_MM
