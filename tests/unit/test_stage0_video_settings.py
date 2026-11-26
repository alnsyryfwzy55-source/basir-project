import shutil
import subprocess

import pytest

from bench.check_video_settings import evaluate, probe

OK = dict(width=3840, height=2160, codec="hevc", bit_rate=90_000_000, color_transfer="bt709", rotation=0)


def pts(n=3600, fps=60.0, drop=(), start=1.0):
    return [start + i / fps for i in range(n) if i not in drop]


def test_good_recording_passes():
    r = evaluate(OK, pts())
    assert r.passed and not r.warnings


def test_portrait_rotation_is_accepted():
    r = evaluate({**OK, "width": 2160, "height": 3840, "rotation": 90}, pts())
    assert r.gates["resolution_3840x2160"]


@pytest.mark.parametrize("w,h", [(1920, 1080), (2560, 1440), (3840, 2160 - 8)])
def test_low_resolution_fails(w, h):
    r = evaluate({**OK, "width": w, "height": h}, pts())
    assert not r.gates["resolution_3840x2160"] and not r.passed


def test_30fps_fails_even_in_4k():
    r = evaluate(OK, pts(1800, 30.0))
    assert not r.gates["fps_ge_59"] and not r.passed


def test_short_recording_fails():
    r = evaluate(OK, pts(1200, 60.0))
    assert not r.gates["duration_ge_60s"]


def test_lost_frames_counted_by_gaps():
    r = evaluate(OK, pts(drop=set(range(500, 560))))
    assert r.lost_frames == 60 and not r.gates["lost_frames_le_1pct"]


def test_hdr_fails():
    assert not evaluate({**OK, "color_transfer": "smpte2084"}, pts()).gates["hdr_off"]


def test_duplicate_timestamps_fail():
    p = pts(); p[100] = p[99]
    assert not evaluate(OK, p).gates["no_duplicate_timestamps"]


def test_h264_and_low_bitrate_are_warnings_not_failures():
    r = evaluate({**OK, "codec": "h264", "bit_rate": 72_000_000}, pts())
    assert r.passed and len(r.warnings) == 2


def test_59_5_fps_like_attempt4_passes_the_fps_gate():
    assert evaluate(OK, pts(3570, 59.5)).gates["fps_ge_59"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg missing")
def test_end_to_end_real_file_is_rejected_for_resolution(tmp_path):
    f = tmp_path / "t.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30", "-t", "3",
                    "-pix_fmt", "yuv420p", str(f)], check=True)
    info, p = probe(str(f))
    assert info["width"] == 320 and len(p) == 90
    r = evaluate(info, p, 2)
    assert not r.passed and r.actual_fps == pytest.approx(30, rel=0.02)
