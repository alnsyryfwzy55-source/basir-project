"""أداء طريقة النقطة البعيدة بمشاهدين محاكَين (اصطناعي، حد أعلى لا ادعاء سريرياً).

النموذج الصحيح: d = FP·(1 + k·s/p) مع ضجيج تقدير المسافة. ثم نموذج مخالف: تسامح بؤرة ΔD0 (يجعل التقدير أدنى بمقدار ΔD0) وانحياز في تقدير المسافة.
يقيس خطأ الديوبتر، ونسبة ضمن ±0.5 D، وكشف قصر النظر (M ≥ 0.5) بالحد الأدنى Wilson.

    python -m bench.farpoint_simulation [--n 300]
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from bench.va_simulation import wilson
from core.visual_acuity.farpoint import classify, fit_far_point

SIZES = [1.5, 3.0, 6.0]


def observe(m, p_mm, k, rng, noise=0.07, delta0=0.0, dist_bias=0.0, reps=2):
    s, d = [], []
    for sz in SIZES:
        for _ in range(reps):
            dd = (1 + k * sz / p_mm) / max(m - delta0, 0.05) * (1 + dist_bias) * np.exp(rng.normal(0, noise)) + rng.normal(0, 0.02)
            s.append(sz)
            d.append(min(max(dd, 0.05), 6.0))
    return s, d


def run(n=300, seed=0, delta0=0.0, dist_bias=0.0, noise=0.07):
    rng = np.random.default_rng(seed)
    err, rows = [], []
    for _ in range(n):
        m = rng.uniform(0.6, 5.0)                   # قصر نظر 0.6 إلى 5 D (بعيد النقطة 1.7 م إلى 0.2 م)
        p, k = rng.uniform(3.0, 5.0), rng.uniform(0.7, 1.4)
        s, d = observe(m, p, k, rng, noise, delta0, dist_bias)
        r = fit_far_point(s, d)
        if r["ok"]:
            err.append(r["myopia_d"] - m)
            rows.append((m, r))
    e = np.array(err)
    return {"n": n, "ok_fraction": len(e) / n, "bias_D": float(e.mean()), "mae_D": float(np.abs(e).mean()), "within_0.5D": float((np.abs(e) <= 0.5).mean()),
            "median_ci_halfwidth_D": float(np.median([(r["myopia_ci95"][1] - r["myopia_ci95"][0]) / 2 for _, r in rows]))}


def detection(n=300, seed=1, delta0=0.0):
    rng = np.random.default_rng(seed)
    tp = tn = nm = nh = 0
    for _ in range(n):
        myopic = rng.random() < 0.5
        m = rng.uniform(0.9, 4.0) if myopic else rng.uniform(0.0, 0.25)
        p, k = rng.uniform(3.0, 5.0), rng.uniform(0.7, 1.4)
        if m < 0.35:                                      # بلا نقطة بعيدة ضمن 3 م: الحروف واضحة طول الوقت
            c = "none"
        else:
            s, d = observe(m, p, k, rng, delta0=delta0)
            c = classify(fit_far_point(s, d))
        if myopic:
            nm += 1
            tp += c in ("myopia", "high")
        else:
            nh += 1
            tn += c == "none"
    return {"sensitivity": tp / nm, "sens_wilson": list(wilson(tp, nm)), "specificity": tn / nh, "spec_wilson": list(wilson(tn, nh))}


def borderline(n=300, seed=2):
    """قصر نظر خفيف جداً (0.35 إلى 0.9 D): المنطقة الصعبة حول حد 0.5. يُبلَّغ توزيع التصنيف، ولا يُعدّ دليل نجاح."""
    rng = np.random.default_rng(seed)
    cnt = {"none": 0, "myopia": 0, "high": 0, "inconclusive": 0}
    for _ in range(n):
        m = rng.uniform(0.35, 0.9)
        p, k = rng.uniform(3.0, 5.0), rng.uniform(0.7, 1.4)
        s, d = observe(m, p, k, rng)
        cnt[classify(fit_far_point(s, d))] += 1
    return {k: v / n for k, v in cnt.items()}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    a = ap.parse_args()
    out = {"model_correct": run(a.n), "focus_tolerance_0.25D": run(a.n, delta0=0.25), "distance_bias_+8%": run(a.n, dist_bias=0.08),
           "detect_model_correct": detection(a.n), "detect_focus_tolerance_0.25D": detection(a.n, delta0=0.25), "borderline_0.35_to_0.9D": borderline(a.n)}
    print(json.dumps(out, indent=1))
