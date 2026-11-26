import cv2
import numpy as np
import pytest

from bench.noise_floor import GATE_NOISE_MM, analyze_centers, analyze_video, window_radial_std


def test_window_std_recovers_known_noise():
    # ضجيج مركز: sigma=0.4 بكسل لكل محور في الإطار الواحد، 60 إطاراً/ث
    rng = np.random.default_rng(1)
    sigma, fps, ppm = 0.4, 60.0, 22.0
    c = rng.normal(0, sigma, (60 * 120, 2))
    est, n = window_radial_std(c, fps, ppm)
    expected = np.sqrt(2) * sigma / np.sqrt(60) / ppm  # متوسط 60 إطاراً
    assert n == 120
    assert abs(est - expected) / expected < 0.15


def test_gate_passes_for_quiet_signal():
    rng = np.random.default_rng(2)
    c = rng.normal(0, 0.3, (3600, 2))
    r = analyze_centers(c, n_read=3600, fps_actual=60.0, px_per_mm=22.0)
    assert r.window_radial_std_mm < GATE_NOISE_MM and r.passed


def test_gate_fails_when_noisy():
    rng = np.random.default_rng(3)
    c = rng.normal(0, 12.0, (3600, 2))
    r = analyze_centers(c, 3600, 60.0, 22.0)
    assert not r.gates["noise_upper95_le_0.0125mm"] and not r.passed


def test_gate_fails_on_low_fps_and_lost_frames_and_scale():
    rng = np.random.default_rng(4)
    c = rng.normal(0, 0.1, (3000, 2))
    r = analyze_centers(c, n_read=3600, fps_actual=30.0, px_per_mm=15.0)
    assert not r.gates["fps_ge_59"]
    assert not r.gates["lost_frames_le_1pct"]
    assert not r.gates["px_per_mm_ge_20"]


def test_too_little_data_is_an_error_not_a_pass():
    with pytest.raises(ValueError):
        window_radial_std(np.zeros((100, 2)), 60.0, 22.0)


def test_drift_is_detected_as_noise():
    # انجراف بطيء (حرارة/اهتزاز) يجب ألا يختفي بالمتوسط
    t = np.arange(3600)
    c = np.stack([t * 0.002, np.zeros_like(t, dtype=float)], axis=1)
    r = analyze_centers(c, 3600, 60.0, 22.0)
    assert not r.gates["noise_upper95_le_0.0125mm"]


def test_end_to_end_video(tmp_path):
    path = tmp_path / "target.avi"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 60.0, (320, 240))
    if not vw.isOpened():
        pytest.skip("MJPG writer unavailable")
    for _ in range(60 * 8):
        img = np.full((240, 320), 200, np.uint8)
        cv2.circle(img, (160, 120), 50, 40, -1, lineType=cv2.LINE_AA)
        vw.write(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
    vw.release()
    r = analyze_video(path, diameter_mm=10.0)
    assert r.n_frames_read == 480 and r.n_frames_used == 480
    assert abs(r.px_per_mm_median - 10.0) < 0.3  # قطر 100 بكسل / 10 ملم
    assert r.window_radial_std_mm < 0.02  # فيديو مثالي: ضجيج الترميز فقط
