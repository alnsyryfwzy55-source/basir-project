import json
from pathlib import Path

import pytest

from bench.capture_gate import evaluate
from core.io.capture_log import CaptureFrame, CaptureLogError, load_capture_log
from core.io.session import load_session

LOCKED = {"exposure_ns": 1_333_333, "iso": 200, "focus_diopters": 2.5, "awb": "locked", "awb_gains": [2.1, 1.0, 1.0, 1.6]}
NOM = 16_666_667


def frames(n=600, drop=(), over=None):
    over = over or {}
    out = []
    for i in range(n):
        if i in drop:
            continue
        d = dict(n=i, ts_ns=10**12 + i * NOM, exp_ns=1_333_333, iso=200, focus_d=2.5, gains=(2.1, 1.0, 1.0, 1.6), lens="2")
        d.update(over.get(i, {}))
        out.append(CaptureFrame(**d))
    return out


def test_fr02_perfect_lock_and_fps():
    r = evaluate(frames(), LOCKED, video_frames=600)
    assert r.lock_pct == 100.0 and r.pass_lock and r.pass_fps and r.pass_lost
    assert 59.9 < r.fps < 60.1 and r.lost_frames == 0 and r.video_frames_match is True


@pytest.mark.parametrize("field,val,key", [("exp_ns", 2_000_000, "exposure"), ("iso", 400, "iso"),
                                           ("focus_d", 2.6, "focus"), ("gains", (2.5, 1.0, 1.0, 1.6), "awb_gains")])
def test_fr02_single_violation_fails_gate(field, val, key):
    r = evaluate(frames(over={300: {field: val}}), LOCKED)
    assert r.lock_violations[key] == 1 and r.lock_pct < 100.0 and not r.pass_lock


def test_fr03_lost_frames_counted_by_gaps():
    r = evaluate(frames(drop={100, 101, 300}), LOCKED, video_frames=597)
    assert r.lost_frames == 3 and abs(r.lost_fraction - 3 / 600) < 1e-9 and r.pass_lost


def test_fr03_too_many_lost_fails():
    r = evaluate(frames(n=600, drop=set(range(100, 120))), LOCKED)
    assert r.lost_frames == 20 and not r.pass_lost


def test_fr03_video_frame_count_mismatch_detected():
    assert evaluate(frames(), LOCKED, video_frames=590).video_frames_match is False


def test_sample_files_match_contract():
    root = Path(__file__).resolve().parents[2] / "capture_app" / "samples"
    s = load_session(root / "session_example.json")
    log = load_capture_log(root / "capture_frames_example.jsonl")
    assert evaluate(log, s.locked, len(log)).pass_lock


def test_log_rejects_non_monotonic_timestamps(tmp_path):
    p = tmp_path / "l.jsonl"
    p.write_text(json.dumps(dict(n=0, ts_ns=5, exp_ns=1, iso=1, focus_d=1.0)) + "\n" + json.dumps(dict(n=1, ts_ns=5, exp_ns=1, iso=1, focus_d=1.0)) + "\n")
    with pytest.raises(CaptureLogError):
        load_capture_log(p)


def test_fr03_kotlin_generated_frame_lines_parse_and_pass():
    """الأسطر مولَّدة بـ FrameLine.kt الفعلي (capture_app/tools/verify_pure_kotlin.sh)."""
    root = Path(__file__).resolve().parents[2] / "capture_app" / "samples"
    log = load_capture_log(root / "kotlin_frame_lines.jsonl")
    r = evaluate(log, LOCKED, len(log))
    assert len(log) == 120 and r.pass_lock and r.pass_fps and r.pass_lost
