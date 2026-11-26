import json
import os
import tempfile
from pathlib import Path

import cv2
import numpy as np
import pytest

from bench.run_video import NOTE, run
from core.io.video_frames import estimate_scale, iter_video_frames, measure_frame, split_halves
from core.geometry.eye_target import MeasureError
from synthetic.eye_model import EyeModel, render, render_labels


def _video(n=24, fps=30.0):
    m = EyeModel(); rng = np.random.default_rng(0)
    img, _ = render(m, 0, 0, noise_sigma=1.0, blur_sigma=0.8, rng=rng)
    bgr = np.stack([img] * 3, -1); frame = np.concatenate([bgr, bgr], 1)
    p = os.path.join(tempfile.mkdtemp(), "v.avi")
    vw = cv2.VideoWriter(p, cv2.VideoWriter_fourcc(*"MJPG"), fps, (frame.shape[1], frame.shape[0]))
    for _ in range(n):
        vw.write(frame)
    vw.release()
    return p, m


def test_video_to_frames_to_results_end_to_end(tmp_path):
    p, m = _video()
    lab = render_labels(m, 0, 0)
    res = run(p, lambda patch: lab, tmp_path / "out", px_per_mm=m.px_per_mm)
    lines = [json.loads(x) for x in (tmp_path / "out" / "frames.jsonl").read_text().splitlines()]
    assert len(lines) == 24 and lines[0]["OD"]["ok"] and lines[0]["OS"]["ok"] and abs(lines[0]["OD"]["pupil_mm"] - 4.0) < 0.4
    assert res["note"] == NOTE and res["steps_source"] == "default_whole_video_as_primary_gaze"
    assert res["frames_ok"] == {"OD": 24, "OS": 24} and abs(res["video_fps"] - 30.0) < 0.5
    assert "tropia" in res["modules"] and res["modules"]["cover"]["skipped"] and res["modules"]["gaze9"]["skipped"]
    assert (tmp_path / "out" / "results.json").exists()


def test_scale_estimation_and_failures_are_explicit(tmp_path):
    p, m = _video(n=12)
    lab = render_labels(m, 0, 0)
    frames = [f for _, f, _ in iter_video_frames(p)]
    est = estimate_scale(frames, lambda patch: lab)
    assert abs(est - m.px_per_mm) / m.px_per_mm < 0.05                        # ±4% سكاني + منظور
    with pytest.raises(MeasureError):
        estimate_scale(frames, lambda patch: np.zeros(patch.shape[:2], np.uint8))      # لا قزحية: لا مقياس مخمَّن
    rec = measure_frame(frames[0], lambda patch: np.zeros(patch.shape[:2], np.uint8), m.px_per_mm)
    assert not rec["OD"]["ok"] and rec["OD"]["reason"] == "blink" and rec["OD"]["pupil_mm"] is None          # الفشل يُسجَّل بسببه
    with pytest.raises(ValueError):
        list(iter_video_frames(str(tmp_path / "missing.mp4")))
    assert len(split_halves(frames[0])) == 2


def test_implausible_scale_estimate_is_refused():
    p, m = _video(n=12)
    frames = [f for _, f, _ in iter_video_frames(p)]
    tiny = np.zeros(frames[0].shape[:2], np.uint8)[:, : frames[0].shape[1] // 2]
    lab = np.ones(tiny.shape, np.uint8); lab[200:280, 100:180] = 2               # قزحية صغيرة جداً (نصف قطر ≈ 40 بكسل ← 7 بكسل/ملم)
    with pytest.raises(MeasureError):
        estimate_scale(frames, lambda patch: lab)


def test_clear_errors_for_missing_empty_or_undecodable_video_and_imageio_fallback(tmp_path, monkeypatch):
    import core.io.video_frames as vf
    with pytest.raises(ValueError, match="not found"):
        list(iter_video_frames(str(tmp_path / "nope.mp4")))
    empty = tmp_path / "empty.mp4"; empty.write_bytes(b"")
    with pytest.raises(ValueError, match="0 bytes"):
        list(iter_video_frames(str(empty)))
    p, m = _video(n=6)
    monkeypatch.setattr(vf, "_open_cv", lambda path: None)                      # كأن OpenCV لا يفك الملف (HEVC)
    pytest.importorskip("imageio_ffmpeg")
    got = list(iter_video_frames(p))
    assert len(got) == 6 and got[0][1].shape[2] == 3 and abs(got[0][2] - 30.0) < 0.5
    got2 = list(iter_video_frames(p, stride=2, max_frames=2))
    assert [g[0] for g in got2] == [0, 2]
    import builtins
    real = builtins.__import__
    monkeypatch.setattr(builtins, "__import__", lambda n, *a, **k: (_ for _ in ()).throw(ImportError("x")) if n == "imageio_ffmpeg" else real(n, *a, **k))
    with pytest.raises(ValueError, match="imageio-ffmpeg"):
        list(iter_video_frames(p))


def test_progress_and_interrupt_keep_partial_results(tmp_path, capsys):
    p, m = _video(n=10)
    lab = render_labels(m, 0, 0)
    calls = {"n": 0}

    def label_fn(patch):
        calls["n"] += 1
        if calls["n"] > 12:                                                    # بعد ستة إطارات تقريباً (نصفان لكل إطار) يُقاطَع التشغيل
            raise KeyboardInterrupt
        return lab
    res = run(p, label_fn, tmp_path / "out", px_per_mm=m.px_per_mm, progress=True)
    assert res["partial"] is True and 3 <= res["frames_measured"] <= 8 and res["frames_expected"] == 10
    assert (tmp_path / "out" / "results.json").exists() and len((tmp_path / "out" / "frames.jsonl").read_text().splitlines()) == res["frames_measured"]
    ok = run(p, lambda patch: lab, tmp_path / "out2", px_per_mm=m.px_per_mm, progress=True)
    assert ok["partial"] is False
    assert "إطاراً" in capsys.readouterr().err                                   # التقدم والوقت المتبقي يُطبعان
