import math

import numpy as np
import pytest

from bench import va_gate, va_simulation as sim
from core.decision.va_rules import decide_eye, decide_pair, load_cfg
from core.visual_acuity import geometry as G
from core.visual_acuity.adaptive import AdaptiveAcuity
from core.visual_acuity.render import landolt_c


def test_va_geometry_logmar_zero_is_one_arcmin():
    assert G.stroke_mm(0.0, 4000.0) == pytest.approx(4000 * math.radians(1 / 60), rel=1e-4)
    assert G.logmar_from_stroke_px(G.stroke_px(0.4, 3000, 3.7), 3000, 3.7) == pytest.approx(0.4, abs=1e-9)
    assert G.px_per_mm_from_card(171.2) == pytest.approx(2.0)


def test_va_measurable_range_floor_rises_when_distance_shrinks():
    near = G.measurable_range(2000, 3.6)[0]
    far = G.measurable_range(5000, 3.6)[0]
    assert near > far


def test_va_render_gap_is_on_the_requested_side_and_size():
    s = 6.0
    for o, (dy, dx) in {"right": (0, 1), "left": (0, -1), "down": (1, 0), "up": (-1, 0)}.items():
        im = landolt_c(s, o).astype(float)
        c = im.shape[0] // 2
        gap = im[c + int(dy * 2 * s), c + int(dx * 2 * s)]          # وسط الحلقة في جهة الفتحة: خلفية بيضاء
        opp = im[c - int(dy * 2 * s), c - int(dx * 2 * s)]          # الجهة المعاكسة: حبر
        assert gap > 200 and opp < 50, o


def test_va_render_is_deterministic_and_centered():
    a, b = landolt_c(4.2, "up"), landolt_c(4.2, "up")
    assert (a == b).all() and a.shape[0] == a.shape[1]


def test_va_estimator_recovers_noiseless_threshold():
    rng = np.random.default_rng(1)
    r, _ = sim.run_eye(0.3, rng, slope=0.05, lapse=0.02)
    assert abs(r["logmar"] - 0.3) < 0.1 and r["ci95"][0] <= r["logmar"] <= r["ci95"][1]


def test_va_floor_and_ceiling_flags():
    rng = np.random.default_rng(2)
    r, _ = sim.run_eye(-0.4, rng, slope=0.04, lapse=0.0)
    assert r["limit"] == "floor"
    r2, _ = sim.run_eye(0.0, rng, mode="random")
    assert r2["limit"] == "ceiling"


def test_va_decision_rules_never_normal_on_bad_quality_or_wide_ci():
    cfg = load_cfg()
    good = {"logmar": 0.0, "ci95": [-0.05, 0.05], "n_trials": 25, "limit": None}
    assert decide_eye(good, {}, cfg)["decision"] == "normal"
    assert decide_eye(good, {"fast_fraction": 0.5}, cfg)["decision"] == "inconclusive"
    assert decide_eye(good, {"distance_error": 0.2}, cfg)["decision"] == "inconclusive"
    assert decide_eye({**good, "n_trials": 5}, {}, cfg)["decision"] == "inconclusive"
    assert decide_eye({**good, "ci95": [-0.2, 0.2]}, {}, cfg)["decision"] == "inconclusive"
    assert decide_eye({"logmar": 0.28, "ci95": [0.2, 0.36], "n_trials": 25, "limit": None}, {}, cfg)["decision"] == "inconclusive"
    assert decide_eye({"logmar": 0.5, "ci95": [0.45, 0.55], "n_trials": 25, "limit": None}, {}, cfg)["decision"] == "refer"
    assert decide_eye(None, None, cfg)["decision"] == "inconclusive"


def test_va_pair_interocular_and_both_normal():
    cfg = load_cfg()
    a = {"logmar": 0.0, "ci95": [-0.04, 0.04], "n_trials": 25, "limit": None}
    b = {"logmar": 0.20, "ci95": [0.16, 0.24], "n_trials": 25, "limit": None}
    a = {**a, "logmar": -0.1, "ci95": [-0.14, -0.06]}
    assert decide_pair(a, a, cfg=cfg)["decision"] == "normal"
    r = decide_pair(a, b, cfg=cfg)
    assert r["decision"] == "refer" and any("interocular" in x for x in r["reasons"])
    assert decide_pair(a, None, cfg=cfg)["decision"] == "inconclusive"


def test_va_simulation_accuracy_targets():
    r = sim.run(n=60, seed=3)
    assert r["agreement"]["within_0.15"] >= 0.95
    assert abs(r["agreement"]["bias"]) <= 0.05
    assert r["detection"]["impaired_normal_FALSE"]["rate"] <= 0.05          # «سليم» خاطئ لضعف واضح
    for m, v in r["adversarial"].items():
        assert v["normal"] == 0.0, m                                       # لا «سليم» أبداً لإجابات عشوائية/ضغط سريع


def _rows(n=60, seed=0, with_decision=True):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n):
        th = rng.uniform(0.35, 0.9) if i < 25 else rng.uniform(-0.1, 0.15)
        for eye in ("OD", "OS"):
            sysv = th + rng.normal(0, 0.03)
            rows.append({"subject_id": f"S{i}", "eye": eye, "system": sysv, "ref": th + rng.normal(0, 0.03), "decision": ("refer" if th >= 0.3 else "normal") if with_decision else None,
                         "reps": [sysv, sysv + rng.normal(0, 0.03)]})
    return rows


def test_va_gate_passes_only_with_clinical_chart_and_sample():
    r = va_gate.evaluate(_rows(), "clinical_etdrs_chart")
    assert r["status"] == "passed", r["reasons"]
    assert va_gate.evaluate(_rows(), "simulated")["status"] == "not_evaluable"
    assert va_gate.evaluate(_rows(n=10), "clinical_etdrs_chart")["status"] == "not_evaluable"


def test_va_gate_fails_on_bias():
    rows = _rows()
    for r in rows:
        r["system"] += 0.2
    assert va_gate.evaluate(rows, "clinical_etdrs_chart")["status"] == "failed"
