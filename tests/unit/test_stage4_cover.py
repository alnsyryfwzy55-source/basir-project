import copy

import numpy as np
import pytest

from core.decision.cover_rules import decide_cover, load_cfg
from core.geometry.hirschberg import load_calibration
from core.modules.cover import CoverEvent, aggregate_events, analyze_event, detect_cover_events
from synthetic.cover_sequence import simulate

CAL = load_calibration()
FPS = 60.0


def _rot(seq):
    out = {}
    for e in ("OD", "OS"):
        v = seq["vec_mm"][e]
        out[e] = np.stack([[CAL[e].x.pd(x) if not np.isnan(x) else np.nan for x in v[:, 0]],
                           [CAL[e].y.pd(y) if not np.isnan(y) else np.nan for y in v[:, 1]]], 1)
    return out


def _run(**kw):
    seq = simulate(**kw)
    ev = detect_cover_events(seq["visible"]["OD"], seq["visible"]["OS"], FPS)
    rot = _rot(seq)
    agg = aggregate_events([analyze_event(e, rot, FPS) for e in ev])
    counts = {e: sum(x.eye == e for x in ev) for e in ("OD", "OS")}
    return seq, ev, agg, counts


def test_fr14_cover_events_are_detected_with_frame_accurate_timing_and_blinks_are_not_covers():
    bad = 0
    for seed in range(40):
        seq = simulate("normal", fps=FPS, cycles=2, seed=seed, blinks=6)
        ev = detect_cover_events(seq["visible"]["OD"], seq["visible"]["OS"], FPS)
        tr = seq["truth_events"]
        assert len(ev) == len(tr) and all(e.eye == t[0] for e, t in zip(ev, tr))
        for e, t in zip(ev, tr):
            if not e.uncertain:                                       # الحافة عند رمش غير مؤكدة بطبيعتها وتُعلَّم
                assert abs(e.t_on_s - t[1]) * FPS <= 2 and abs(e.t_off_s - t[2]) * FPS <= 2
            bad += e.uncertain
    assert bad < 0.2 * 40 * 8                                         # نسبة الحواف غير المؤكدة صغيرة


def test_fr14_both_eyes_hidden_for_long_is_lost_face_not_a_cover_and_inputs_validated():
    od = np.ones(600, bool); os_ = np.ones(600, bool)
    od[100:300] = False; os_[100:300] = False                        # فقدان وجه 3.3 ث
    assert detect_cover_events(od, os_, FPS) == []
    with pytest.raises(ValueError):
        detect_cover_events(od, os_[:10], FPS)
    with pytest.raises(ValueError):
        detect_cover_events(od, os_, 0)


def test_fr14_manifest_tropia_movement_matches_known_deviation():
    for kind_eye, d in (("OD", -15.0), ("OS", -15.0), ("OD", 12.0)):
        seq, ev, agg, counts = _run(kind="manifest", deviating_eye=kind_eye, d_nasal_pd=d, fps=FPS, cycles=3, seed=5)
        mv = agg["manifest"][kind_eye]
        assert mv["n_events"] >= 3 and abs(mv["median"][0] - (-d)) < 2.0, (kind_eye, d, mv)          # تتحرك نحو التثبيت بمقدار الانحراف
        assert mv["spread"] < 3.0


def test_fr14_latent_deviation_is_seen_on_uncover_and_vertical_too():
    seq, ev, agg, counts = _run(kind="latent", deviating_eye="OD", d_nasal_pd=-12.0, fps=FPS, cycles=3, seed=6)
    for e in ("OD", "OS"):
        assert abs(agg["latent"][e]["median"][0] - 12.0) < 2.0
    seq, ev, agg, counts = _run(kind="latent", d_up_pd=8.0, fps=FPS, cycles=3, seed=7)          # يعود من الأعلى ← حركة لأسفل (−)
    assert abs(agg["latent"]["OD"]["median"][1] + 8.0) < 2.0


def test_fr17_cover_decisions():
    n = decide_cover(*_run(kind="normal", fps=FPS, cycles=3, seed=1)[2:])
    assert n["decision"] == "normal" and n["value"] < 4
    r = decide_cover(*_run(kind="manifest", deviating_eye="OD", d_nasal_pd=-15.0, fps=FPS, cycles=3, seed=2)[2:])
    assert r["decision"] == "refer" and r["kind"] == "manifest" and r["direction"] == "exo" and r["eye"] == "OD" and "decision.cover.refer_pd" in r["reasons"][0]
    e = decide_cover(*_run(kind="manifest", deviating_eye="OS", d_nasal_pd=12.0, fps=FPS, cycles=3, seed=3)[2:])
    assert e["decision"] == "refer" and e["direction"] == "eso"
    lat = decide_cover(*_run(kind="latent", d_nasal_pd=-14.0, fps=FPS, cycles=3, seed=4)[2:])
    assert lat["decision"] == "refer" and lat["kind"] == "latent" and lat["direction"] == "exo"
    mid = decide_cover(*_run(kind="manifest", deviating_eye="OD", d_nasal_pd=-9.0, fps=FPS, cycles=3, seed=8)[2:])
    assert mid["decision"] == "inconclusive"                          # قرب العتبة ضمن عدم اليقين


def test_fr17_too_few_events_never_normal_and_config_controls_thresholds():
    one = decide_cover(*_run(kind="normal", fps=FPS, cycles=1, seed=9)[2:])
    assert one["decision"] == "inconclusive" and "min_events_per_eye" in one["reasons"][0]
    seq, ev, agg, counts = _run(kind="manifest", deviating_eye="OD", d_nasal_pd=-15.0, fps=FPS, cycles=3, seed=2)
    cfg = copy.deepcopy(load_cfg()); cfg["refer_pd"] = 40.0
    assert decide_cover(agg, counts, cfg)["decision"] == "normal"
    assert decide_cover(agg, counts) == decide_cover(agg, counts)


def test_fr14_a_covered_eye_frame_is_not_measurable_so_visibility_comes_from_the_chain():
    from core.modules.eye_frame import measure_eye
    from synthetic.eye_model import EyeModel, render, render_labels
    m = EyeModel()
    img, _ = render(m, 0, 0, noise_sigma=2.0, rng=np.random.default_rng(0))
    assert measure_eye(img, render_labels(m, 0, 0), m.px_per_mm).ok
    covered = np.full_like(img, 20)                                    # غطاء معتم: لا قزحية في القناع
    r = measure_eye(covered, np.zeros(img.shape, np.uint8), m.px_per_mm)
    assert not r.ok and r.reason == "blink"


def _an(eye, fellow_move, covered_move=None):
    return {"eye_covered": eye, "t_on_s": 0.0, "t_off_s": 3.0, "cover_move_fellow": fellow_move, "uncover_move_covered": covered_move}


def test_one_outlier_event_is_excluded_and_reported_but_a_split_majority_is_inconclusive():
    ev = [_an("OS", [-1.0, 0.0]), _an("OS", [0.0, 0.5]), _an("OS", [-1.0, 0.2]), _an("OS", [-38.0, 1.0])]
    agg = aggregate_events(ev)
    v = agg["manifest"]["OD"]
    assert v["n_events"] == 4 and v["n_inliers"] == 3 and len(v["outliers"]) == 1 and abs(v["median"][0] + 1.0) < 0.6
    counts = {"OD": 3, "OS": 3}
    d = decide_cover(agg, counts)
    assert d["decision"] == "normal" and any("outlier" in r for r in d["reasons"])
    split = aggregate_events([_an("OS", [0.0, 0.0]), _an("OS", [0.0, 0.0]), _an("OS", [20.0, 0.0]), _an("OS", [20.0, 0.0])])
    ds = decide_cover(split, counts)
    assert ds["decision"] == "inconclusive" and "disagree" in " ".join(ds["reasons"])


def test_a_short_hidden_period_is_not_a_cover_event_with_the_protocol_minimum_duration():
    from core.modules.cover import load_detect_cfg
    dc = load_detect_cfg()
    assert dc["min_cover_s"] >= 2.0
    od = np.ones(900, bool); os_ = np.ones(900, bool)
    od[100:166] = False                                   # 1.1 ث: يد عابرة لا غطاء
    od[400:580] = False                                   # 3 ث: غطاء حقيقي
    ev = detect_cover_events(od, os_, FPS, dc["min_cover_s"], dc["max_gap_s"], dc["max_blink_s"])
    assert len(ev) == 1 and ev[0].frame_on == 400
