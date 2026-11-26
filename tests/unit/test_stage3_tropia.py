import copy

import numpy as np
import pytest

from bench.hirschberg_calibrate import IPD_HALF_MM, eye_model, fixation_yaw_deg
from bench.rotation_calibration import measure_vector_mm
from core.decision.tropia_rules import decide_tropia, load_cfg
from core.geometry.hirschberg import AxisCal, fit_axis, load_calibration
from core.modules.tropia import measure_deviation

CAL = load_calibration()
CFG0 = {**load_cfg(), "kappa_prior_deg": 0.0, "kappa_sd_deg": 0.0, "hirschberg_rel_sd": 0.0}      # العالم الميكانيكي الاصطناعي بلا زاوية كابا (ADR-26): اختبارات الهندسة بدونها
OD, OS = eye_model(-IPD_HALF_MM), eye_model(+IPD_HALF_MM)
PPM = OD.px_per_mm


def pd_deg(pd):
    return float(np.degrees(np.arctan(pd / 100.0)))


def _dev(od_dyaw=0.0, od_dpitch=0.0, os_dyaw=0.0, os_dpitch=0.0, seed=0, sigma_px=3.0, absolute=False):
    """زوايا بالدرجة نسبة إلى التثبيت على الكاميرا (أو مطلقة إن absolute)."""
    y_od = od_dyaw + (0 if absolute else fixation_yaw_deg(OD)); y_os = os_dyaw + (0 if absolute else fixation_yaw_deg(OS))
    v_od = measure_vector_mm(OD, y_od, od_dpitch, seed=seed)
    v_os = measure_vector_mm(OS, y_os, os_dpitch, seed=seed + 1)
    return measure_deviation(v_od, v_os, CAL["OD"], CAL["OS"], PPM, sigma_px)


def test_fr13_calibration_is_stored_deterministic_and_near_the_published_hirschberg_ratio():
    for eye in ("OD", "OS"):
        assert -21 < CAL[eye].x.a1 < -17 and -21 < CAL[eye].y.a1 < -17            # ≈ 19 PD/ملم (الأدبيات 19.9±1.9)
    with pytest.raises(ValueError):
        fit_axis(np.arange(3.0), np.arange(3.0))
    assert AxisCal(-19.0, -0.4).pd(0.0) == 0.0


def test_fr13_orthophoria_is_zero_and_target_offset_cancels_between_eyes():
    d0 = _dev()
    assert abs(d0.horizontal_pd) < 1.0 and abs(d0.vertical_pd) < 1.0
    # الهدف مزاح لليمين: العينان تدوران 4 درجات إلى اليمين معاً (خطأ مشترك) فيتلاشى في الفرق بين العينين
    d1 = _dev(od_dyaw=4.0, os_dyaw=4.0)
    assert abs(d1.horizontal_pd) < 1.5, d1.horizontal_pd
    d2 = _dev(od_dpitch=3.0, os_dpitch=3.0)
    assert abs(d2.vertical_pd) < 1.5, d2.vertical_pd


def test_fr13_recovers_known_horizontal_and_vertical_deviation_within_one_and_a_half_pd():
    errs = []
    for k, pd in enumerate((6, 10, 15, 20, 30)):
        exo_od = _dev(od_dyaw=-pd_deg(pd), seed=k)                    # OD يدور للخارج
        eso_os = _dev(os_dyaw=-pd_deg(pd), seed=k + 10)               # OS يدور للداخل (نحو الأنف = يسار الصورة)
        hyper_od = _dev(od_dpitch=-pd_deg(pd), seed=k + 20)           # OD لأعلى
        errs += [abs(exo_od.horizontal_pd - pd), abs(eso_os.horizontal_pd + pd), abs(hyper_od.vertical_pd - pd)]
        assert exo_od.deviating_eye == "OD" and eso_os.deviating_eye == "OS"
    assert max(errs) < 1.5, max(errs)


def test_fr17_decisions_from_synthetic_pairs():
    assert decide_tropia(_dev(), CFG0)["decision"] == "normal"
    exo = decide_tropia(_dev(od_dyaw=-pd_deg(18)), CFG0)
    assert exo["decision"] == "refer" and exo["direction"] == "exo" and exo["deviating_eye"] == "OD" and "decision.tropia.refer_pd" in exo["reasons"][0]
    eso = decide_tropia(_dev(os_dyaw=-pd_deg(18)), CFG0)
    assert eso["decision"] == "refer" and eso["direction"] == "eso"
    vert = decide_tropia(_dev(od_dpitch=-pd_deg(15)), CFG0)
    assert vert["decision"] == "refer" and vert["direction"] == "hyper_OD"
    assert decide_tropia(_dev(od_dyaw=-pd_deg(10)), CFG0)["decision"] == "inconclusive"          # على العتبة ضمن عدم اليقين


def test_fr17_symmetric_far_fixation_is_flagged_without_kappa_and_not_referred_with_kappa():
    far = _dev(absolute=True)                                         # العينان متوازيتان (نظر بعيد) بدل التقارب على العدسة
    assert far.carry < 0.7 and far.horizontal_pd > 12                  # IPD÷المسافة ≈ 15.5 PD عند 40 سم
    d0 = decide_tropia(far, CFG0)
    assert d0["decision"] == "refer" and d0["deviating_eye"] is None and any("symmetric pattern" in r for r in d0["reasons"])
    assert decide_tropia(far)["decision"] != "refer"                    # مع كابا المتوقعة يهبط 15.5 إلى نحو 3 درجات منشور ضمن عدم اليقين


def test_fr17_missing_eye_inconclusive_and_thresholds_from_config_and_validation():
    assert decide_tropia(None)["decision"] == "inconclusive"
    cfg = copy.deepcopy(CFG0); cfg["refer_pd"] = 40.0
    assert decide_tropia(_dev(od_dyaw=-pd_deg(18)), cfg)["decision"] == "normal"        # العتبة من الإعداد لا الكود
    with pytest.raises(ValueError):
        measure_deviation((0, 0), (0, 0), CAL["OD"], CAL["OS"], 0, 3.0)
    a, b = decide_tropia(_dev(od_dyaw=-pd_deg(18)), CFG0), decide_tropia(_dev(od_dyaw=-pd_deg(18)), CFG0)
    assert a == b


def test_decision_thresholds_follow_the_documented_evidence_table():
    import yaml
    from pathlib import Path
    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml").read_text(encoding="utf-8"))
    ev = (Path(__file__).resolve().parents[2] / "docs" / "threshold_evidence.md").read_text(encoding="utf-8")
    assert cfg["tropia"]["refer_pd"] == 8 and "AAPOS" in ev and "`tropia.refer_pd` | **8**" in ev            # العتبة مقرونة بمصدرها في جدول الأدلة
    for key in ("mrd1_refer_mm", "asymmetry_refer_mm"):
        assert key in cfg["ptosis"] and key in ev
    assert "anisocoria_refer_mm" in ev and "receded_break_mm" in ev
