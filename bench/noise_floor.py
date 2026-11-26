"""أرضية الضجيج (المرحلة 0): هدف دائري ثابت أمام هاتف ثابت، فيديو 60 ثانية.

الاستخدام:
    python -m bench.noise_floor VIDEO --diameter-mm 10 --out reports/stage0_noise.json

المقياس: نقسم الفيديو إلى نوافذ طولها ثانية واحدة، ونأخذ متوسط مركز الهدف في كل نافذة،
ثم الانحراف المعياري الشعاعي بين متوسطات النوافذ (sqrt(var_x + var_y)) بالملم.
هذا يطابق ما سيفعله القياس الحقيقي (متوسط عبر الإطارات). البوابة: <= 0.0125 ملم.
الحكم (قاعدة 5 في docs/specification.md): الحد الأعلى أحادي الطرف 95% للانحراف المعياري (كاي-تربيع، df = عدد النوافذ - 1)
لا القيمة المتوسطة. الفاصل يفترض استقلال النوافذ؛ مع انجراف بطيء يكون أوسع فعلاً، فالحكم متفائل قليلاً.
تنبيه: الهدف المطبوع يحاكي الانعكاس القرني فقط، فهذه أرضية دنيا لا الدقة السريرية.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np
import yaml

from core.aggregation.intervals import std_upper
from core.calibration.sticker import detect_sticker
from core.quality.frame_quality import assess_frame

GATE_NOISE_MM = 0.0125
GATE_MIN_FPS = 59.0
GATE_MAX_LOST_FRACTION = 0.01
GATE_MIN_PX_PER_MM = 20.0


@dataclass
class NoiseReport:
    n_frames_read: int
    n_frames_used: int
    lost_fraction: float
    actual_fps: float
    px_per_mm_median: float
    frame_level_radial_std_mm: float
    window_radial_std_mm: float
    window_radial_std_upper95_mm: float
    n_windows: int
    gates: dict
    passed: bool


def window_radial_std(centers_px: np.ndarray, fps: float, px_per_mm: float, window_s: float = 1.0):
    """centers_px: (N,2). يرجع (std_mm بين متوسطات النوافذ، عدد النوافذ)."""
    w = max(1, int(round(window_s * fps)))
    n_win = len(centers_px) // w
    if n_win < 5:
        raise ValueError(f"not enough data: {n_win} windows (need >= 5)")
    means = centers_px[: n_win * w].reshape(n_win, w, 2).mean(axis=1)
    var = means.var(axis=0, ddof=1)
    return float(np.sqrt(var.sum()) / px_per_mm), n_win


def analyze_centers(
    centers_px: np.ndarray, n_read: int, fps_actual: float, px_per_mm: float, fps_nominal: float | None = None
) -> NoiseReport:
    n_used = len(centers_px)
    lost = 1.0 - n_used / n_read if n_read else 1.0
    frame_std = float(np.sqrt(centers_px.var(axis=0, ddof=1).sum()) / px_per_mm)
    win_std, n_win = window_radial_std(centers_px, fps_actual, px_per_mm)
    win_upper = std_upper(win_std, n_win - 1)
    gates = {
        "fps_ge_59": fps_actual >= GATE_MIN_FPS,
        "lost_frames_le_1pct": lost <= GATE_MAX_LOST_FRACTION,
        "px_per_mm_ge_20": px_per_mm >= GATE_MIN_PX_PER_MM,
        "noise_upper95_le_0.0125mm": win_upper <= GATE_NOISE_MM,
    }
    return NoiseReport(
        n_read, n_used, lost, fps_actual, px_per_mm, frame_std, win_std, win_upper, n_win, gates, all(gates.values())
    )


def analyze_video(path: str | Path, diameter_mm: float, quality_cfg=None) -> NoiseReport:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise FileNotFoundError(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    centers, scales, n_read = [], [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        n_read += 1
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        if quality_cfg is not None and not assess_frame(gray, quality_cfg).ok:
            continue
        r = detect_sticker(gray, diameter_mm)
        if r is None:
            continue
        centers.append(r.center)
        scales.append(r.px_per_mm)
    cap.release()
    if not centers:
        raise RuntimeError("no usable frames: sticker never detected")
    return analyze_centers(np.array(centers), n_read, fps, float(np.median(scales)))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--diameter-mm", type=float, default=10.0)
    ap.add_argument("--out", default="reports/stage0_noise.json")
    args = ap.parse_args(argv)
    rep = analyze_video(args.video, args.diameter_mm)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(asdict(rep), indent=2), encoding="utf-8")
    print(yaml.safe_dump(asdict(rep), sort_keys=False))
    print("PASSED" if rep.passed else "FAILED: fix the capture setup, do not relax the gate")
    return 0 if rep.passed else 1


if __name__ == "__main__":
    sys.exit(main())
