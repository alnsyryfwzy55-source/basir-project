"""أرضية الضجيج النسبية لهدف عين بلمعة (المرحلة 0، ADR-16): متجه (اللمعة ← مركز الحوف) بعد متوسط ثانية.

    python -m bench.eye_target_noise VIDEO.mp4 --px-per-mm 22 --out reports/stage0_eye_target.json

الهدف: عين مطبوعة أو نموذج عين فيه قزحية داكنة على خلفية فاتحة ولمعة (انعكاس نقطي من الفلاش).
الحكم (قاعدة 5 + ADR-15/16): الحد الأعلى أحادي الطرف 95% للانحراف المعياري الشعاعي لمتجه النوافذ <= 0.0125 ملم على 60 ث.
المطلق (حركة مركز الحوف وحدها) يُبلَّغ ولا يحكم.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np

from bench.noise_floor import GATE_NOISE_MM, window_radial_std
from core.aggregation.intervals import std_upper
from core.geometry.eye_target import MeasureError, glint_to_limbus_vector, locate_iris

MIN_SECONDS = 59.0


@dataclass
class EyeNoiseReport:
    n_frames: int
    n_measured: int
    failed_fraction: float
    seconds: float
    px_per_mm: float
    relative_window_std_mm: float
    relative_upper95_mm: float
    absolute_limbus_window_std_mm: float
    absolute_limbus_upper95_mm: float
    n_windows: int
    gates: dict
    passed: bool


def analyze_series(vec_px: np.ndarray, limbus_px: np.ndarray, n_frames: int, fps: float, px_per_mm: float) -> EyeNoiseReport:
    """vec_px: (N,2) متجه اللمعة←الحوف؛ limbus_px: (N,2) مركز الحوف المطلق (للإبلاغ فقط)."""
    n = len(vec_px)
    rel, nw = window_radial_std(vec_px, fps, px_per_mm)
    ab, _ = window_radial_std(limbus_px, fps, px_per_mm)
    seconds = n_frames / fps
    failed = 1.0 - n / n_frames if n_frames else 1.0
    rel_up, ab_up = std_upper(rel, nw - 1), std_upper(ab, nw - 1)
    gates = {
        "relative_upper95_le_0.0125mm": rel_up <= GATE_NOISE_MM,
        "duration_ge_59s": seconds >= MIN_SECONDS,
        "measurement_failures_le_1pct": failed <= 0.01,
    }
    return EyeNoiseReport(n_frames, n, failed, seconds, px_per_mm, rel, rel_up, ab, ab_up, nw, gates, all(gates.values()))


def analyze_video(path: str, px_per_mm: float) -> EyeNoiseReport:
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise FileNotFoundError(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    vec, lim, n_read, init = [], [], 0, None
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        n_read += 1
        g = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        try:
            if init is None:
                init = locate_iris(g)
            v, lb, _ = glint_to_limbus_vector(g, init[0], init[1])
        except MeasureError:
            continue
        vec.append(v)
        lim.append(lb.center)
    cap.release()
    if len(vec) < 10:
        raise RuntimeError("target not measurable")
    return analyze_series(np.array(vec), np.array(lim), n_read, fps, px_per_mm)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--px-per-mm", type=float, required=True, help="من الملصق/القدمة، لا من افتراض")
    ap.add_argument("--out", default="reports/stage0_eye_target.json")
    a = ap.parse_args(argv)
    r = analyze_video(a.video, a.px_per_mm)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(asdict(r), indent=1), encoding="utf-8")
    print(json.dumps(asdict(r), indent=1))
    print("PASSED (relative gate)" if r.passed else "NOT PASSED: fix capture/algorithm; do not relax the gate")
    return 0 if r.passed else 1


if __name__ == "__main__":
    sys.exit(main())
