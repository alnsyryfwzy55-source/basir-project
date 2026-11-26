"""بنود بوابة المرحلة 0 التي تُحسب من قياسات المنضدة: الخطية، المعايرة، فلتر الجودة، أثر الضغط.

كلها دوال نقية تأخذ أرقاماً مقاسة (من تشغيل حقيقي) وتحكم بحد فاصل الثقة 95% (قاعدة 5). لا تحتوي بيانات.

    python -m bench.stage0_gates linearity   --csv displacement.csv   # أعمدة: true_mm,measured_mm
    python -m bench.stage0_gates calibration --csv calib.csv          # أعمدة: caliper_px_per_mm,measured_px_per_mm
    python -m bench.stage0_gates quality     --csv labels.csv         # أعمدة: label(good|blur|exposure[|blink]),rejected(0|1)
    python -m bench.stage0_gates compression --csv edges.csv          # أعمدة: bitrate_mbps,edge_x_px,edge_y_px (نفس المشهد)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict, dataclass

import numpy as np
from scipy import stats as st

from core.aggregation.intervals import std_upper, wilson_interval

SLOPE_TARGET, SLOPE_TOL = 1.00, 0.02
RESID_MAX_MM = 0.02
CALIB_MAX_ERR = 0.02
QUALITY_MIN_DETECT, QUALITY_MAX_FALSE_REJECT = 0.99, 0.05
MIN_QUALITY_FRAMES = 1000
MIN_LINEARITY_POINTS = 10  # 0.1 إلى 2 ملم بخطوة 0.1 = 20 نقطة؛ أقل من 10 لا يكفي لفاصل ثقة مفيد


@dataclass
class LinearityResult:
    n: int
    slope: float
    slope_ci95: tuple[float, float]
    intercept_mm: float
    resid_rms_mm: float
    resid_rms_upper95_mm: float
    gates: dict
    passed: bool


def linearity(true_mm, measured_mm) -> LinearityResult:
    x, y = np.asarray(true_mm, float), np.asarray(measured_mm, float)
    n = len(x)
    if n < MIN_LINEARITY_POINTS or len(y) != n:
        raise ValueError(f"need >= {MIN_LINEARITY_POINTS} paired points")
    if np.ptp(x) < 1.0:
        raise ValueError("displacement range must span at least 1 mm")
    r = st.linregress(x, y)
    tcrit = st.t.ppf(0.975, n - 2)
    ci = (r.slope - tcrit * r.stderr, r.slope + tcrit * r.stderr)
    resid = y - (r.intercept + r.slope * x)
    rms = float(np.sqrt(np.sum(resid ** 2) / (n - 2)))
    rms_up = std_upper(rms, n - 2)
    gates = {
        "slope_ci95_within_1.00+-0.02": ci[0] >= SLOPE_TARGET - SLOPE_TOL and ci[1] <= SLOPE_TARGET + SLOPE_TOL,
        "resid_rms_upper95_le_0.02mm": rms_up <= RESID_MAX_MM,
    }
    return LinearityResult(n, float(r.slope), (float(ci[0]), float(ci[1])), float(r.intercept), rms, rms_up,
                           gates, all(gates.values()))


@dataclass
class CalibrationResult:
    n: int
    mean_abs_rel_err: float
    max_abs_rel_err: float
    mean_rel_err_ci95: tuple[float, float]
    passed: bool


def calibration(caliper_ppm, measured_ppm) -> CalibrationResult:
    c, m = np.asarray(caliper_ppm, float), np.asarray(measured_ppm, float)
    if len(c) < 5:
        raise ValueError("need >= 5 sessions")
    e = (m - c) / c
    mean, sem = e.mean(), e.std(ddof=1) / np.sqrt(len(e))
    t = st.t.ppf(0.975, len(e) - 1)
    ci = (float(mean - t * sem), float(mean + t * sem))
    # البوابة: خطأ <= 2%. نحكم بأسوأ حد من الفاصل مع التباين بين الجلسات، وبأسوأ جلسة منفردة أيضاً.
    worst = float(np.abs(e).max())
    return CalibrationResult(len(e), float(np.abs(e).mean()), worst, ci, worst <= CALIB_MAX_ERR)


@dataclass
class QualityResult:
    n_frames: int
    detect_rate: dict
    false_reject: dict
    gates: dict
    passed: bool
    notes: list


def quality_filter(labels, rejected) -> QualityResult:
    """labels: good|blur|blink لكل إطار؛ rejected: هل رفضه الفلتر. الحكم بحدود Wilson."""
    labels = list(labels)
    rej = [bool(int(r)) for r in rejected]
    if len(labels) != len(rej):
        raise ValueError("labels/rejected length mismatch")
    if len(labels) < MIN_QUALITY_FRAMES:
        raise ValueError(f"need >= {MIN_QUALITY_FRAMES} labelled frames, got {len(labels)}")
    bad = [(l, r) for l, r in zip(labels, rej) if l in ("blur", "exposure", "blink")]
    good = [(l, r) for l, r in zip(labels, rej) if l == "good"]
    if not bad or not good:
        raise ValueError("need both good and bad frames")
    # ADR-17: الرمش خارج بوابة المرحلة 0 (يُبلَّغ إن وُجد، ولا يحكم). الحكم على الضبابية/التعريض فقط.
    bad = [(l, r) for l, r in zip(labels, rej) if l in ("blur", "exposure")]
    if not bad:
        raise ValueError("need labelled 'blur' frames (blink is deferred to stage 1, ADR-17)")
    detected = sum(r for _, r in bad)
    fr = sum(r for _, r in good)
    d_lo, d_hi = wilson_interval(detected, len(bad))
    f_lo, f_hi = wilson_interval(fr, len(good))
    per_kind = {}
    notes = []
    for kind in ("blur", "exposure", "blink"):
        k = [r for l, r in zip(labels, rej) if l == kind]
        per_kind[kind] = None if not k else {"n": len(k), "detected": sum(k), "wilson95": wilson_interval(sum(k), len(k))}
    notes.append("blink detection is deferred to the stage 1 gate (ADR-17); reported only, not judged")
    gates = {
        "detect_lower95_ge_0.99": d_lo >= QUALITY_MIN_DETECT,
        "false_reject_upper95_le_0.05": f_hi <= QUALITY_MAX_FALSE_REJECT,
    }
    return QualityResult(len(labels), {"overall": (detected, len(bad), (d_lo, d_hi)), **per_kind},
                         {"rejected": fr, "n_good": len(good), "wilson95": (f_lo, f_hi)}, gates, all(gates.values()), notes)


@dataclass
class CompressionResult:
    bitrates: list
    max_edge_shift_px: float
    note: str


def compression(bitrate_mbps, edge_x_px, edge_y_px) -> CompressionResult:
    """أثر الضغط: إزاحة موضع الحافة بين معدلات البت لمشهد ثابت. المواصفات لا تحدد عتبة، فلا حكم نجاح هنا."""
    b = np.asarray(bitrate_mbps, float)
    ex, ey = np.asarray(edge_x_px, float), np.asarray(edge_y_px, float)
    levels = sorted(set(b.tolist()))
    if len(levels) < 2:
        raise ValueError("need at least two bitrates")
    means = np.array([[ex[b == l].mean(), ey[b == l].mean()] for l in levels])
    shift = max(np.hypot(*(means[i] - means[j])) for i in range(len(levels)) for j in range(i))
    return CompressionResult(levels, float(shift), "no frozen threshold in docs/specification.md: report only; threshold needs a written decision")


def _read(path, cols):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    return [[r[c] for r in rows] for c in cols]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=["linearity", "calibration", "quality", "compression"])
    ap.add_argument("--csv", required=True)
    a = ap.parse_args(argv)
    if a.kind == "linearity":
        t, m = _read(a.csv, ["true_mm", "measured_mm"]); r = linearity(map(float, t), map(float, m))
    elif a.kind == "calibration":
        c, m = _read(a.csv, ["caliper_px_per_mm", "measured_px_per_mm"]); r = calibration(list(map(float, c)), list(map(float, m)))
    elif a.kind == "quality":
        l, j = _read(a.csv, ["label", "rejected"]); r = quality_filter(l, j)
    else:
        b, x, y = _read(a.csv, ["bitrate_mbps", "edge_x_px", "edge_y_px"]); r = compression(list(map(float, b)), list(map(float, x)), list(map(float, y)))
    print(json.dumps(asdict(r), indent=1, default=float))
    return 0 if getattr(r, "passed", True) else 1


if __name__ == "__main__":
    sys.exit(main())
