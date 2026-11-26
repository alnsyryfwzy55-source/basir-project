import copy

import pytest

from core.decision.ptosis_rules import decide_ptosis, load_cfg
from core.modules.ptosis import measure_lids
from synthetic.eye_model import EyeModel, Lids, geometry, render_labels

M = EyeModel()


def _m(cover_upper, yaw=0, pitch=0):
    lab = render_labels(M, yaw, pitch, lids=Lids(cover_upper=cover_upper, cover_lower=0.08))
    return measure_lids(lab, geometry(M, yaw, pitch)[1], M.px_per_mm)


def _d(a, b, cfg=None):
    return decide_ptosis(_m(a) if a is not None else None, _m(b) if b is not None else None, M.px_per_mm, cfg)


def test_fr17_symmetric_normal_eyes_are_normal():
    d = _d(0.12, 0.14)
    assert d["decision"] == "normal" and d["asymmetry_mm"] < 0.5 and "OD" in d["mrd1_mm"]


def test_fr17_unilateral_ptosis_is_found_by_comparing_the_two_eyes():
    d = _d(0.12, 0.31)                                       # MRD1 ≈ 4.5 مقابل 2.2: كلاهما فوق 2 ملم لكن الفرق > 1 ملم
    assert d["decision"] == "refer" and any("asymmetry" in r for r in d["reasons"])
    assert d["mrd1_mm"]["OS"] > 2.0


def test_fr17_bilateral_ptosis_is_found_by_the_absolute_threshold():
    d = _d(0.40, 0.40)                                       # المتماثلان: الفرق صفر والمطلق وحده يكشف
    assert d["decision"] == "refer" and d["asymmetry_mm"] < 0.1 and any("mrd1_refer_mm" in r for r in d["reasons"])


def test_fr17_borderline_is_inconclusive_not_normal():
    d = _d(0.325, 0.325)                                     # MRD1 ≈ 2.07 ملم: على العتبة 2 ملم ضمن عدم اليقين
    assert d["decision"] == "inconclusive" and any("near" in r for r in d["reasons"])
    near = decide_ptosis(_m(0.12), _m(0.12 + 1.0 / 11.8 * 0.95), M.px_per_mm)   # فرق ≈ 0.95 ملم قرب عتبة 1 ملم
    assert near["decision"] == "inconclusive"


def test_fr17_single_or_missing_eye_never_normal():
    assert _d(0.12, None)["decision"] == "inconclusive"
    assert _d(None, None)["decision"] == "inconclusive"
    assert _d(0.40, None)["decision"] == "refer"            # تدلٍّ واضح من عين واحدة يُحال (الاتجاه الآمن)


def test_fr17_failed_measurement_is_not_used():
    bad = measure_lids(render_labels(M, 0, 0), (5, 5), M.px_per_mm)          # لمعة خارج فتحة العين
    assert not bad.ok
    d = decide_ptosis(_m(0.12), bad, M.px_per_mm)
    assert d["decision"] == "inconclusive" and d["eyes_used"] == ["OD"]


def test_fr17_thresholds_come_from_config_and_input_is_validated():
    cfg = copy.deepcopy(load_cfg())
    assert _d(0.12, 0.31, cfg)["decision"] == "refer"
    cfg["asymmetry_refer_mm"] = 5.0                          # تغيير العتبة في الإعداد يغيّر القرار، لا الكود
    assert _d(0.12, 0.31, cfg)["decision"] == "normal"       # MRD1 للعينين فوق 2 ملم بوضوح، والفرق (2.3) دون العتبة الجديدة
    with pytest.raises(ValueError):
        decide_ptosis(_m(0.12), _m(0.12), 0)
    a, b = decide_ptosis(_m(0.2), _m(0.2), M.px_per_mm), decide_ptosis(_m(0.2), _m(0.2), M.px_per_mm)
    assert a == b
