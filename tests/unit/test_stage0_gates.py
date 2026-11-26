import numpy as np
import pytest

from bench.stage0_gates import calibration, compression, linearity, quality_filter
from core.aggregation.intervals import chi2_ppf, std_ci, std_upper, wilson_interval


def test_wilson_known_values():
    lo, hi = wilson_interval(70, 70)
    assert abs(lo - 0.9480) < 1e-3 and hi == 1.0
    lo, hi = wilson_interval(0, 10)
    assert lo < 1e-9 and abs(hi - 0.2775) < 1e-3
    with pytest.raises(ValueError):
        wilson_interval(5, 4)


def test_chi2_against_scipy():
    from scipy import stats
    for df in (1, 5, 9, 29, 59, 120):
        for q in (0.025, 0.05, 0.5, 0.95, 0.975):
            assert chi2_ppf(q, df) == pytest.approx(stats.chi2.ppf(q, df), rel=1e-8)


def test_std_upper_is_above_point_estimate_and_shrinks_with_n():
    assert std_upper(1.0, 9) > std_upper(1.0, 59) > 1.0
    lo, hi = std_ci(1.0, 29)
    assert lo < 1.0 < hi


def test_noise_upper_bound_used_for_gate():
    from bench.noise_floor import analyze_centers
    rng = np.random.default_rng(7)
    ppm = 40.0
    # قيمة نقطية 0.0119 ملم على 30 نافذة: تحت البوابة بالمتوسط، وفوقها بالحد الأعلى 95%
    per_frame = 0.0119 * ppm * np.sqrt(60) / np.sqrt(2)
    c = rng.normal(0, per_frame, (30 * 60, 2))
    r = analyze_centers(c, len(c), 60.0, ppm)
    assert r.window_radial_std_upper95_mm > r.window_radial_std_mm
    if r.window_radial_std_mm <= 0.0125 < r.window_radial_std_upper95_mm:
        assert not r.passed


def test_linearity_passes_perfect_and_fails_scaled():
    x = np.arange(0.1, 2.01, 0.1)
    rng = np.random.default_rng(1)
    ok = linearity(x, x + rng.normal(0, 0.003, len(x)))
    assert ok.passed, ok
    bad = linearity(x, x * 1.05 + rng.normal(0, 0.003, len(x)))
    assert not bad.gates["slope_ci95_within_1.00+-0.02"]
    noisy = linearity(x, x + rng.normal(0, 0.05, len(x)))
    assert not noisy.passed


def test_linearity_rejects_too_few_or_narrow_range():
    with pytest.raises(ValueError):
        linearity([0.1, 0.2, 0.3], [0.1, 0.2, 0.3])
    with pytest.raises(ValueError):
        linearity(np.linspace(0, 0.5, 20), np.linspace(0, 0.5, 20))


def test_calibration_uses_worst_session():
    c = np.full(8, 30.0)
    assert calibration(c, c * 1.005).passed
    m = c * 1.005; m[3] = 30.0 * 1.03
    assert not calibration(c, m).passed


def _labels(n_good=800, n_blur=150, n_blink=150):
    return ["good"] * n_good + ["blur"] * n_blur + ["blink"] * n_blink


def test_quality_gate_pass_and_fail_by_wilson():
    labels = _labels(800, 400, 400)
    rej = [0] * 800 + [1] * 800
    assert quality_filter(labels, rej).passed
    # 99% بالقيمة النقطية لكن الحد الأدنى لـ Wilson أقل: يفشل
    labels = _labels(900, 50, 50)
    rej = [0] * 900 + [1] * 99 + [0]
    r = quality_filter(labels, rej)
    assert not r.gates["detect_lower95_ge_0.99"]


def test_quality_gate_blink_is_reported_not_judged():
    labels = ["good"] * 800 + ["blur"] * 400
    r = quality_filter(labels, [0] * 800 + [1] * 400)
    assert r.passed and r.detect_rate["blink"] is None and r.notes      # ADR-17
    labels = _labels(800, 400, 300)
    r = quality_filter(labels, [0] * 800 + [1] * 400 + [0] * 300)       # الرمش غير مكشوف: لا يُفشل بوابة 0
    assert r.passed and r.detect_rate["blink"]["detected"] == 0


def test_quality_gate_requires_blur_frames():
    with pytest.raises(ValueError):
        quality_filter(["good"] * 900 + ["blink"] * 200, [0] * 1100)


def test_quality_needs_1000_frames():
    with pytest.raises(ValueError):
        quality_filter(["good"] * 10 + ["blur"] * 10, [0] * 10 + [1] * 10)


def test_compression_reports_shift_without_verdict():
    r = compression([40, 40, 80, 80], [10.0, 10.0, 10.2, 10.2], [5, 5, 5, 5])
    assert r.max_edge_shift_px == pytest.approx(0.2)
    assert not hasattr(r, "passed")


def test_blur_sample_size_needed_for_wilson_gate():
    # 300 إطاراً ضبابياً مكشوفة كلها لا تكفي (Wilson الأدنى 98.7%)؛ يلزم 381 بلا خطأ، 563 بخطأ واحد، 726 بخطأين
    labels = ["good"] * 800 + ["blur"] * 300
    assert not quality_filter(labels, [0] * 800 + [1] * 300).passed
    labels = ["good"] * 800 + ["blur"] * 381
    assert quality_filter(labels, [0] * 800 + [1] * 381).passed
