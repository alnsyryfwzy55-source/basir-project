import csv

import numpy as np
import pytest

from bench.stage2_gate import ACCEPTED_EVIDENCE, evaluate, icc_2_1, load_csv


def _rows(n_persons=60, n_cases=20, bias=0.0, noise=0.15, ref_noise=0.2, seed=0, decide=True):
    rng = np.random.default_rng(seed)
    rows = []
    for i in range(n_persons):
        case = i < n_cases
        for eye in ("OD", "OS"):
            true = rng.uniform(0.3, 1.5) if (case and eye == "OD") else rng.uniform(3.0, 5.0)
            s = true + bias + rng.normal(0, noise)
            rows.append({"subject_id": f"S{i}", "eye": eye, "system": s, "ref1": true + rng.normal(0, ref_noise), "ref2": true + rng.normal(0, ref_noise),
                         "decision": ("refer" if s <= 2.0 else "normal") if decide else "inconclusive",
                         "reps": [s, s + rng.normal(0, 0.1), s + rng.normal(0, 0.1)]})
    return rows


def test_icc_known_values():
    x = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    assert icc_2_1(x, x) == pytest.approx(1.0)
    assert icc_2_1(x, x + 10) < 0.2                       # انحياز كبير يخفض اتفاق المطلق (ICC من النوع 2,1)
    assert np.isnan(icc_2_1(x[:2], x[:2]))


def test_a_good_dataset_with_clinical_evidence_passes_and_reports_person_level_cis():
    r = evaluate(_rows(n_persons=70, n_cases=25), ACCEPTED_EVIDENCE)
    assert r["status"] == "passed" and r["passed"] and all(r["checks"].values()), r["reasons"]
    assert r["n_persons"] == 70 and r["n_ptosis_persons"] == 25
    lo, hi = r["agreement"]["ci95"]["bias"]
    assert lo <= r["agreement"]["bias"] <= hi and abs(r["agreement"]["bias"]) < 0.1
    assert r["detection"]["sens_wilson95"][0] >= 0.85 and r["repeatability"]["cr_mm"] < 0.5


def test_never_passes_without_clinical_evidence_or_with_a_small_sample():
    syn = evaluate(_rows(), "synthetic")
    assert syn["status"] == "not_evaluable" and not syn["passed"] and "exploratory" in syn["reasons"][0]
    small = evaluate(_rows(n_persons=15, n_cases=5), ACCEPTED_EVIDENCE)
    assert small["status"] == "not_evaluable" and "sample too small" in " ".join(small["reasons"])


def test_bias_wide_limits_and_inconclusive_are_judged_by_the_worst_confidence_bound():
    biased = evaluate(_rows(bias=0.5), ACCEPTED_EVIDENCE)
    assert biased["status"] == "failed" and not biased["checks"]["bias"]
    noisy = evaluate(_rows(noise=0.9), ACCEPTED_EVIDENCE)
    assert not noisy["checks"]["loa"] and noisy["status"] == "failed"
    nodec = evaluate(_rows(decide=False), ACCEPTED_EVIDENCE)                # «غير حاسم» لا يُحذف من المقام: الحساسية والنوعية صفر
    assert nodec["detection"]["sens"] == 0.0 and nodec["detection"]["inconclusive_rate"] == 1.0 and nodec["status"] == "failed"


def test_csv_round_trip_and_determinism(tmp_path):
    rows = _rows(n_persons=12, n_cases=4)
    p = tmp_path / "d.csv"
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["subject_id", "eye", "system_mrd1_mm", "ref1_mrd1_mm", "ref2_mrd1_mm", "system_decision", "system_rep1", "system_rep2"])
        for r in rows:
            w.writerow([r["subject_id"], r["eye"], r["system"], r["ref1"], r["ref2"], r["decision"], r["reps"][0], r["reps"][1]])
    loaded = load_csv(p)
    assert len(loaded) == 24 and loaded[0]["system"] == pytest.approx(rows[0]["system"]) and len(loaded[0]["reps"]) == 2
    a, b = evaluate(loaded, "unknown"), evaluate(loaded, "unknown")
    assert a["agreement"] == b["agreement"]


def test_even_perfect_detection_cannot_pass_the_wilson_bound_with_too_few_cases():
    few = evaluate(_rows(n_persons=60, n_cases=20), ACCEPTED_EVIDENCE)           # 20 من 20 صحيحة: الحد الأدنى Wilson ≈ 0.84 < 0.85
    assert few["detection"]["sens"] == 1.0 and few["detection"]["sens_wilson95"][0] < 0.85
    assert not few["checks"]["sensitivity"] and few["status"] == "failed"
