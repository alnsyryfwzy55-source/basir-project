"""بوابة فلتر الجودة على إطارات حقيقية معلَّمة بأسماء المقاطع (المرحلة 0، ADR-17: بلا رمش).

    python -m bench.quality_frames --good good.mp4 --blur blur_focus.mp4 blur_motion.mp4 \\
        [--exposure dark.mp4 bright.mp4] --out reports/stage0_quality.json

كل إطار يأخذ تسمية مقطعه (جيد/ضبابي/تعريض). لتفادي ضبط العتبة على بيانات الحكم: أول 20% زمنياً من كل مقطع
لمعايرة عتبة الوضوح، والـ80% الباقية فقط للحكم (يلزم 1000 إطار في جزء الحكم). العتبة تُقترح ولا تُكتب في configs تلقائياً (تغييرها قرار مكتوب).
الحكم بحدود Wilson (bench.stage0_gates.quality_filter): 99% كشف أدنى، 5% رفض خاطئ أعلى، 1000 إطار على الأقل.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from bench.stage0_gates import quality_filter
from core.quality.frame_quality import QualityConfig, assess_frame


def frame_metrics(path: str, stride: int = 1) -> list[tuple[float, float, float]]:
    """(الوضوح، متوسط اللمعان، نسبة التشبع) لكل إطار على الإطار الأصلي (قاعدة 11)."""
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise FileNotFoundError(path)
    out, i = [], 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        if i % stride == 0:
            q = assess_frame(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY), QualityConfig(0, 1.0, 0, 255))
            out.append((q.sharpness, q.mean_luma, q.clipped_fraction))
        i += 1
    cap.release()
    return out


def _rejected(m, cfg: QualityConfig) -> bool:
    sharp, mean, clipped = m
    return sharp < cfg.min_sharpness or clipped > cfg.max_clipped_fraction or mean < cfg.min_mean_luma or mean > cfg.max_mean_luma


def calibrate_sharpness(good: list, bad: list, base: QualityConfig) -> float:
    """عتبة وضوح تعظّم (معدل كشف الرديء − معدل رفض الجيد) على بيانات المعايرة فقط."""
    cands = sorted({m[0] for m in good + bad})
    best, best_score = base.min_sharpness, -2.0
    for t in cands:
        cfg = QualityConfig(t, base.max_clipped_fraction, base.min_mean_luma, base.max_mean_luma)
        det = np.mean([_rejected(m, cfg) for m in bad]) if bad else 0.0
        fr = np.mean([_rejected(m, cfg) for m in good]) if good else 0.0
        if det - fr > best_score:
            best, best_score = t, det - fr
    return float(best)


CALIB_FRACTION = 0.2


def run(clips: dict[str, list], base: QualityConfig = QualityConfig()) -> dict:
    """clips: {label: [قوائم مقاييس لكل مقطع]}. أول 20% معايرة، والباقي حكم."""
    calib = {k: [] for k in clips}
    test = {k: [] for k in clips}
    for label, lst in clips.items():
        for ms in lst:
            h = int(len(ms) * CALIB_FRACTION)
            calib[label] += ms[:h]
            test[label] += ms[h:]
    thr = calibrate_sharpness(calib.get("good", []), calib.get("blur", []) + calib.get("exposure", []), base)
    cfg = QualityConfig(thr, base.max_clipped_fraction, base.min_mean_luma, base.max_mean_luma)
    labels, rej = [], []
    for label, ms in test.items():
        for m in ms:
            labels.append(label)
            rej.append(int(_rejected(m, cfg)))
    res = quality_filter(labels, rej)
    return {"proposed_min_sharpness": thr, "defaults_min_sharpness": base.min_sharpness,
            "n_calibration": sum(len(v) for v in calib.values()), "result": asdict(res)}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--good", nargs="+", required=True)
    ap.add_argument("--blur", nargs="+", required=True)
    ap.add_argument("--exposure", nargs="*", default=[])
    ap.add_argument("--out", default="reports/stage0_quality.json")
    a = ap.parse_args(argv)
    clips = {"good": [frame_metrics(p) for p in a.good], "blur": [frame_metrics(p) for p in a.blur],
             "exposure": [frame_metrics(p) for p in a.exposure]}
    clips = {k: v for k, v in clips.items() if v}
    r = run(clips)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(r, indent=1, default=float), encoding="utf-8")
    print(json.dumps(r, indent=1, default=float))
    return 0 if r["result"]["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
