import copy
import math

import numpy as np
import pytest

from core.decision.gaze9_rules import decide_gaze9, load_cfg
from core.geometry.hirschberg import fit_2d, load_calibration_2d
from core.modules.gaze9 import POSITIONS, asymmetry, deviation_by_position, expected_rotation_pd, window_vectors
from synthetic.gaze9_sequence import simulate

CAL = load_calibration_2d()
FPS = 60.0


def _dev(roll=0.0, comp_roll=None, **kw):
    s = simulate(roll_deg=roll, **kw)
    w = window_vectors(s["t_s"], s["vec_mm"]["OD"], s["vec_mm"]["OS"], s["steps"], FPS)
    return deviation_by_position(w, CAL, s["px_per_mm"], 3.0, roll_deg=roll if comp_roll is None else comp_roll)


def test_fr15_expected_rotation_geometry_is_symmetric_and_zero_at_primary():
    assert expected_rotation_pd(-31, 0, 0) == (0.0, 0.0) or all(abs(v) < 1e-9 for v in expected_rotation_pd(-31, 0, 0))
    ex, _ = expected_rotation_pd(-31, 1, 0); ex2, _ = expected_rotation_pd(-31, -1, 0)
    assert 33 < ex < 40 and -40 < ex2 < -33                            # ≈ ±20° ≈ ±36 درجة منشور
    assert expected_rotation_pd(31, 0, -1)[1] < -20 and expected_rotation_pd(31, 0, 1)[1] > 20


def test_fr15_calibration_2d_fit_validation_and_accuracy():
    with pytest.raises(ValueError):
        fit_2d(np.arange(5.0), np.arange(5.0), np.arange(5.0), np.arange(5.0))
    for eye in ("OD", "OS"):
        assert -21 < CAL[eye].cx[0] < -17 and -22 < CAL[eye].cy[1] < -17      # ≈ 19 درجة منشور لكل ملم


def test_fr15_orthophoria_gives_near_zero_deviation_at_all_nine_positions():
    d = _dev(seed=1)
    assert len(d) == 9
    assert max(abs(v["H"]) for v in d.values()) < 1.5 and max(abs(v["V"]) for v in d.values()) < 1.0
    a = asymmetry(d)
    assert a["range_h_pd"] < 2.5 and a["range_v_pd"] < 1.5


def test_fr15_recovers_known_deviation_in_chosen_directions():
    h = {"image_right": 14.0, "down_image_right": 9.0, "image_left": -4.0}
    v = {"up": 8.0, "up_image_left": 12.0}
    d = _dev(seed=2, h_exo_pd=h, v_hyper_pd=v)
    for k, x in h.items():
        assert abs(d[k]["H"] - x) < 1.5, (k, d[k]["H"], x)
    for k, x in v.items():
        assert abs(d[k]["V"] - x) < 1.5, (k, d[k]["V"], x)
    assert abs(d["primary"]["H"]) < 1.5


def test_fr15_head_roll_is_a_common_mode_error_that_cancels_between_the_eyes_and_compensation_is_exact():
    for roll in (8.0, 15.0):
        comp = _dev(seed=3, roll=roll, comp_roll=roll)
        nocomp = _dev(seed=3, roll=roll, comp_roll=0.0)
        for d in (comp, nocomp):                                        # الميلان يدوّر متجهي العينين معاً فيتلاشى في الفرق (ADR-08)
            assert max(abs(v["H"]) for v in d.values()) < 2.0 and max(abs(v["V"]) for v in d.values()) < 2.0
        assert max(abs(v["V"]) for v in comp.values()) <= max(abs(v["V"]) for v in nocomp.values()) + 0.3


def test_fr17_gaze9_decisions():
    n = decide_gaze9(_dev(seed=4))
    assert n["decision"] == "normal" and n["value"] < 4 and len(n["positions_measured"]) == 9
    r = decide_gaze9(_dev(seed=5, h_exo_pd={"image_right": 14.0, "image_left": -3.0}))
    assert r["decision"] == "refer" and "decision.gaze9.asymmetry_refer_pd" in r["reasons"][0] and r["h_max_at"] == "image_right"
    rv = decide_gaze9(_dev(seed=6, v_hyper_pd={"up_image_left": 18.0}))
    assert rv["decision"] == "refer" and "vertical" in rv["reasons"][0]
    pat = decide_gaze9(_dev(seed=7, h_exo_pd={"up": 15.0, "up_image_right": 15.0, "up_image_left": 15.0}))
    assert pat["decision"] == "refer" and pat["pattern"] == "V"
    mid = decide_gaze9(_dev(seed=8, h_exo_pd={"image_right": 9.0}))
    assert mid["decision"] == "inconclusive"                            # قرب العتبة ضمن عدم اليقين


def test_fr17_gaze9_missing_positions_never_normal_and_thresholds_from_config():
    few = decide_gaze9(_dev(seed=9, missing=("up", "down", "image_left")))
    assert few["decision"] == "inconclusive" and "min_positions" in few["reasons"][0]
    nopri = decide_gaze9({k: v for k, v in _dev(seed=9).items() if k != "primary"})
    assert nopri["decision"] == "inconclusive"
    d = _dev(seed=5, h_exo_pd={"image_right": 14.0})
    cfg = copy.deepcopy(load_cfg()); cfg["asymmetry_refer_pd"] = 40.0
    assert decide_gaze9(d, cfg)["decision"] == "normal"
    assert decide_gaze9(d) == decide_gaze9(d)
    with pytest.raises(ValueError):
        deviation_by_position({}, CAL, 0, 3.0)
