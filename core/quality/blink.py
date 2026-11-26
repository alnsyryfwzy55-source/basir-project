"""كشف الرمش من قناع التقسيم (FR-06، ADR-17).

المقياس: نسبة القزحية المرئية = مساحة القزحية في القناع ÷ مساحة قرص القزحية الكامل (π R²)، حيث R نصف قطر الحوف المتوقع بالبكسل من
معايرة بكسل/ملم (ADR-09). العين المفتوحة يغطي جفنها العلوي جزءاً قليلاً (نحو 0.15 إلى 0.25 من القطر) فتبقى النسبة مرتفعة؛ وفي الرمش
تنخفض إلى ما دون العتبة. عتبة النسبة مبدئية (configs/pipeline_v1.yaml) وغير مجمّدة، وبوابة الرمش (كشف ≥ 99%) تحتاج إطارات معلَّمة.
يفضّل «رمش/غير مؤكد» عند الشك (قاعدة 16): إن لم يوجد قناع قزحية أصلاً فالإطار يُعدّ غير صالح.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from core.perception.postprocess import IRIS, keep_largest

_CFG = Path(__file__).resolve().parents[2] / "configs" / "pipeline_v1.yaml"


def load_min_visible_fraction() -> float:
    return float(yaml.safe_load(_CFG.read_text(encoding="utf-8"))["blink"]["min_iris_visible_fraction"])


def iris_visible_fraction(labels: np.ndarray, expected_radius_px: float) -> float:
    if expected_radius_px <= 0:
        raise ValueError("expected_radius_px must be positive")
    iris = keep_largest(labels == IRIS)
    return float(iris.sum()) / (np.pi * expected_radius_px ** 2)


def is_blink(labels: np.ndarray, expected_radius_px: float, min_fraction: float | None = None) -> bool:
    thr = load_min_visible_fraction() if min_fraction is None else min_fraction
    return iris_visible_fraction(labels, expected_radius_px) < thr
