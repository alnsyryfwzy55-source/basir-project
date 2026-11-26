"""بنود بوابة المرحلة 0 التي يمكن قياسها من سجل التصوير (لا تحتاج تحليل صورة):
ثبات القفل، السرعة الفعلية، الإطارات المفقودة، وتطابق عدد الإطارات مع الفيديو.

    python -m bench.capture_gate session.json capture_frames.jsonl [--video-frames N]
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from dataclasses import asdict, dataclass

from core.io.capture_log import CaptureFrame, load_capture_log
from core.io.session import load_session

GATE_LOCK_PCT = 100.0
GATE_MIN_FPS = 59.0
GATE_MAX_LOST_FRACTION = 0.01
FOCUS_TOL_DIOPTER = 1e-3   # الحد الذي لا تعدّه الواجهة تغيّراً حقيقياً؛ التعريض وISO بلا تسامح
GAINS_TOL = 1e-3
GAP_FACTOR = 1.5           # فجوة أكبر من 1.5 فترة إطار تُعدّ إطاراً مفقوداً


@dataclass
class CaptureGate:
    frames: int
    lock_pct: float
    lock_violations: dict
    fps: float
    lost_frames: int
    lost_fraction: float
    video_frames_match: bool | None
    pass_lock: bool
    pass_fps: bool
    pass_lost: bool


def evaluate(frames: list[CaptureFrame], locked: dict, video_frames: int | None = None) -> CaptureGate:
    if len(frames) < 2:
        raise ValueError("need at least 2 frames")
    viol = {"exposure": 0, "iso": 0, "focus": 0, "awb_gains": 0}
    bad = 0
    lg = locked.get("awb_gains")
    for f in frames:
        v = []
        if f.exp_ns != locked["exposure_ns"]: viol["exposure"] += 1; v.append(1)
        if f.iso != locked["iso"]: viol["iso"] += 1; v.append(1)
        if abs(f.focus_d - locked["focus_diopters"]) > FOCUS_TOL_DIOPTER: viol["focus"] += 1; v.append(1)
        if lg is not None and (f.gains is None or any(abs(a - b) > GAINS_TOL for a, b in zip(f.gains, lg))):
            viol["awb_gains"] += 1; v.append(1)
        bad += bool(v)
    dts = [b.ts_ns - a.ts_ns for a, b in zip(frames, frames[1:])]
    nominal = statistics.median(dts)
    lost = sum(max(round(dt / nominal) - 1, 0) for dt in dts if dt > GAP_FACTOR * nominal)
    span_s = (frames[-1].ts_ns - frames[0].ts_ns) / 1e9
    fps = (len(frames) - 1) / span_s
    lost_frac = lost / (len(frames) + lost)
    lock_pct = 100.0 * (len(frames) - bad) / len(frames)
    match = None if video_frames is None else (video_frames == len(frames))
    return CaptureGate(len(frames), lock_pct, viol, fps, lost, lost_frac, match,
                       lock_pct >= GATE_LOCK_PCT, fps >= GATE_MIN_FPS, lost_frac <= GATE_MAX_LOST_FRACTION)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("session"); ap.add_argument("log"); ap.add_argument("--video-frames", type=int)
    a = ap.parse_args()
    s = load_session(a.session)
    r = evaluate(load_capture_log(a.log), s.locked, a.video_frames)
    print(json.dumps(asdict(r), indent=1))
    return 0 if (r.pass_lock and r.pass_fps and r.pass_lost and r.video_frames_match is not False) else 1


if __name__ == "__main__":
    sys.exit(main())
