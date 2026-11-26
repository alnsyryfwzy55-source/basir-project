"""قراءة سجل إطارات التصوير (capture_frames.jsonl) الذي ينتجه تطبيق التصوير (FR-03)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

REQUIRED = ("n", "ts_ns", "exp_ns", "iso", "focus_d")


class CaptureLogError(ValueError):
    pass


@dataclass(frozen=True)
class CaptureFrame:
    n: int
    ts_ns: int
    exp_ns: int
    iso: int
    focus_d: float
    gains: tuple | None
    lens: str | None


def load_capture_log(path: str | Path) -> list[CaptureFrame]:
    frames: list[CaptureFrame] = []
    for i, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        d = json.loads(line)
        for k in REQUIRED:
            if k not in d:
                raise CaptureLogError(f"line {i}: missing {k}")
        g = d.get("gains")
        frames.append(CaptureFrame(int(d["n"]), int(d["ts_ns"]), int(d["exp_ns"]), int(d["iso"]),
                                   float(d["focus_d"]), tuple(g) if g else None, d.get("lens")))
    for a, b in zip(frames, frames[1:]):
        if b.ts_ns <= a.ts_ns:
            raise CaptureLogError(f"non-increasing timestamp at frame {b.n}")
    return frames
