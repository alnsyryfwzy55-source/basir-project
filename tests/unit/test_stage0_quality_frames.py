import cv2
import numpy as np
import pytest

from bench.quality_frames import calibrate_sharpness, frame_metrics, run
from core.quality.frame_quality import QualityConfig


def _clip(rng, n, mean_sharp, spread):
    return [(float(abs(rng.normal(mean_sharp, spread))), 128.0, 0.0) for _ in range(n)]


def test_calibration_uses_only_first_fifth_and_gate_uses_the_rest():
    rng = np.random.default_rng(1)
    clips = {"good": [_clip(rng, 1000, 400, 40)], "blur": [_clip(rng, 300, 8, 4), _clip(rng, 300, 12, 5)]}
    r = run(clips)
    assert r["n_calibration"] == 320 and r["result"]["n_frames"] == 1280 and 12 < r["proposed_min_sharpness"] < 400
    assert r["result"]["passed"]


def test_overlapping_distributions_fail_the_gate():
    rng = np.random.default_rng(2)
    clips = {"good": [_clip(rng, 1000, 100, 60)], "blur": [_clip(rng, 1000, 60, 40)]}
    assert not run(clips)["result"]["passed"]


def test_too_few_frames_is_an_error_not_a_pass():
    rng = np.random.default_rng(3)
    with pytest.raises(ValueError):
        run({"good": [_clip(rng, 100, 400, 10)], "blur": [_clip(rng, 100, 5, 2)]})


def test_exposure_clips_count_as_bad_frames():
    rng = np.random.default_rng(4)
    dark = [(300.0, 5.0, 0.0)] * 600                       # حاد لكن معتم جداً: يُرفض بالتعريض لا بالوضوح
    clips = {"good": [_clip(rng, 1000, 400, 40)], "blur": [_clip(rng, 600, 8, 3)], "exposure": [dark]}
    r = run(clips)
    assert r["result"]["detect_rate"]["exposure"]["detected"] == r["result"]["detect_rate"]["exposure"]["n"]


def test_end_to_end_with_real_files(tmp_path):
    def write(name, blur):
        path = tmp_path / name
        vw = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 60.0, (320, 240))
        if not vw.isOpened():
            pytest.skip("MJPG writer unavailable")
        rng = np.random.default_rng(9)
        for _ in range(60):
            img = np.full((240, 320), 200, np.uint8)
            cv2.circle(img, (160, 120), 50, 40, -1, lineType=cv2.LINE_AA)
            if blur:
                img = cv2.GaussianBlur(img, (0, 0), blur)
            img = np.clip(img + rng.normal(0, 3, img.shape), 0, 255).astype(np.uint8)
            vw.write(cv2.cvtColor(img, cv2.COLOR_GRAY2BGR))
        vw.release()
        return str(path)
    g, b = frame_metrics(write("g.avi", 0)), frame_metrics(write("b.avi", 6))
    assert len(g) == len(b) == 60 and np.median(g, axis=0)[0] > 5 * np.median(b, axis=0)[0]
