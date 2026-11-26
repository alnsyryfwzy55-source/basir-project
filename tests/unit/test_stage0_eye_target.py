import numpy as np
import pytest

from bench.eye_target_noise import analyze_series
from core.geometry.eye_target import locate_iris
from core.geometry.eye_target import MeasureError, find_glint, fit_limbus, glint_to_limbus_vector
from synthetic.eye_target import EyeSpec, render


def _spec(rng, shift=(0, 0)):
    c = (320 + shift[0], 240 + shift[1])
    return c, EyeSpec(c, (100.0, 97.0), 3.0, (c[0] + 8.0, c[1] - 5.0))


def test_limbus_and_glint_subpixel_accuracy_on_clean_synthetic():
    rng = np.random.default_rng(3)
    e_l, e_g = [], []
    for _ in range(40):
        c, s = _spec(rng, rng.uniform(-1, 1, 2))
        img = render(s, noise_sigma=2.0, blur_sigma=0.8, rng=rng)
        v, lim, g = glint_to_limbus_vector(img, (320, 240), 100)
        e_l.append(np.hypot(lim.center[0] - c[0], lim.center[1] - c[1]))
        e_g.append(np.hypot(g[0] - s.glint_center[0], g[1] - s.glint_center[1]))
    assert np.median(e_l) < 0.1 and np.percentile(e_l, 95) < 0.2
    assert np.median(e_g) < 0.1


def test_partial_eyelid_occlusion_does_not_break_fit_badly():
    rng = np.random.default_rng(4)
    c, s = _spec(rng)
    img = render(s, noise_sigma=2.0, rng=rng)
    img[:int(c[1] - 55), :] = 180            # الجفن يغطي نحو ربع القوس العلوي
    lim = fit_limbus(img, (320, 240), 100)
    err = np.hypot(lim.center[0] - c[0], lim.center[1] - c[1])
    assert err < 1.5, err                    # أقل دقة من الحالة النظيفة، لكن لا ينهار (الدقة الحقيقية تُقاس في المرحلة 1)


def test_missing_glint_and_missing_edges_raise_instead_of_guessing():
    flat = np.full((480, 640), 120, np.uint8)
    with pytest.raises(MeasureError):
        find_glint(flat, (320, 240), 50)
    with pytest.raises(MeasureError):
        fit_limbus(flat, (320, 240), 100)


def test_locate_iris_finds_dark_disc():
    rng = np.random.default_rng(5)
    _, s = _spec(rng)
    (cx, cy), r = locate_iris(render(s))
    assert abs(cx - 320) < 2 and abs(cy - 240) < 2 and abs(r - 98) < 6


def _sequence(n, fps, common_motion_px, indep_px, seed=6):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / fps
    drift = np.stack([0.037 * t, 0.02 * t], 1) * common_motion_px            # انجراف الهاتف/الحامل المشترك
    jitter = rng.normal(0, 0.45 * common_motion_px, (n, 2))
    limbus = np.array([320.0, 240.0]) + drift + jitter + rng.normal(0, indep_px, (n, 2))
    glint = np.array([328.0, 235.0]) + drift + jitter + rng.normal(0, indep_px, (n, 2))
    return glint - limbus, limbus


def test_common_motion_cancels_in_relative_metric_but_not_in_absolute():
    vec, lim = _sequence(3600, 60.0, common_motion_px=1.0, indep_px=0.05)
    r = analyze_series(vec, lim, 3600, 60.0, 40.0)
    assert r.relative_upper95_mm < r.absolute_limbus_upper95_mm / 5
    assert r.passed                                          # الحركة المشتركة وحدها لا تُفشل البوابة النسبية


def test_independent_detection_noise_fails_the_relative_gate():
    vec, lim = _sequence(3600, 60.0, common_motion_px=1.0, indep_px=3.0)
    r = analyze_series(vec, lim, 3600, 60.0, 40.0)
    assert not r.gates["relative_upper95_le_0.0125mm"] and not r.passed


def test_short_recording_cannot_pass():
    vec, lim = _sequence(1800, 60.0, 0.1, 0.01)
    r = analyze_series(vec, lim, 1800, 60.0, 40.0)
    assert not r.gates["duration_ge_59s"] and not r.passed


def test_many_failed_frames_cannot_pass():
    vec, lim = _sequence(3000, 60.0, 0.1, 0.01)
    r = analyze_series(vec, lim, 3600, 60.0, 40.0)
    assert not r.gates["measurement_failures_le_1pct"]


def test_end_to_end_video_relative_noise_is_tiny_with_common_motion(tmp_path):
    import cv2
    from bench.eye_target_noise import analyze_video
    path = tmp_path / "eye.avi"
    vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 60.0, (320, 240))
    if not vw.isOpened():
        pytest.skip("MJPG writer unavailable")
    rng = np.random.default_rng(8)
    for i in range(60 * 8):
        sh = (0.02 * i / 60 + rng.normal(0, 0.4), 0.01 * i / 60 + rng.normal(0, 0.4))   # حركة مشتركة
        c = (160 + sh[0], 120 + sh[1])
        s = EyeSpec(c, (50.0, 48.0), 2.0, (c[0] + 4.0, c[1] - 3.0), glint_sigma=1.6)
        vw.write(cv2.cvtColor(render(s, shape=(240, 320), noise_sigma=1.5, rng=rng), cv2.COLOR_GRAY2BGR))
    vw.release()
    r = analyze_video(str(path), px_per_mm=20.0)
    assert r.n_measured >= 0.99 * r.n_frames
    assert r.relative_window_std_mm < r.absolute_limbus_window_std_mm / 3
    assert not r.passed and not r.gates["duration_ge_59s"]     # 8 ث فقط: لا يجتاز مهما كان الضجيج


def test_printed_eye_target_pdf_recovers_known_vector(tmp_path):
    """الهدف المطبوع (PDF متجهي) له متجه لمعة←حوف معروف هندسياً: (+1.0, -0.6) ملم في إحداثيات الصورة."""
    import shutil
    import subprocess
    import sys
    from pathlib import Path

    import cv2
    if not shutil.which("pdftoppm"):
        pytest.skip("pdftoppm missing")
    root = Path(__file__).resolve().parents[2]
    pdf = tmp_path / "eye.pdf"
    subprocess.run([sys.executable, str(root / "tools/make_target_pdf.py"), str(pdf), "--eye"], check=True)
    subprocess.run(["pdftoppm", "-r", "254", "-png", str(pdf), str(tmp_path / "p")], check=True)
    img = cv2.imread(str(next(tmp_path.glob("p*.png"))), 0)       # 10 بكسل/ملم
    for ex in (148.5 - 31.0, 148.5 + 31.0):
        v, lim, _ = glint_to_limbus_vector(img, (int(ex * 10), 950), 60)
        assert v[0] / 10 == pytest.approx(1.0, abs=0.02) and v[1] / 10 == pytest.approx(-0.6, abs=0.02)
        assert 2 * lim.axes[0] / 10 == pytest.approx(12.0, abs=0.05)
