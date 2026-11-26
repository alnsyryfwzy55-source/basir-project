"""دقة مسار حدة البصر بمشاهدين محاكَين (مسار حدة البصر، ADR-22). **اصطناعي: حد أعلى لا ادعاء سريرياً.**

مشاهد له عتبة حقيقية معروفة، ومنحنى استجابة مختلف عمداً عن نموذج المقدِّر (ميل وغفلة وتخمين)، مع أخطاء مسافة ومعايرة شاشة.
يقيس: الانحياز، حدود التوافق 95%، نسبة ضمن ±0.15 (المواصفة)، تكرارية، ونسبة «سليم»/«إحالة»/«غير حاسم» عند عتبة 0.3 مع فاصل Wilson، وحالات خصومية
(إجابات عشوائية، ضغط سريع) التي يجب ألا تُنتج «سليم» أبداً.

    python -m bench.va_simulation [--n 300] [--out reports/va_simulation.json]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np

from core.decision.va_rules import decide_eye, load_cfg
from core.visual_acuity.adaptive import AdaptiveAcuity, p_correct

LO, HI = -0.10, 1.30


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(c - h, 0.0), min(c + h, 1.0))


def run_eye(true_logmar: float, rng, slope: float | None = None, lapse: float | None = None, dist_err: float = 0.0, scale_err: float = 0.0,
            mode: str = "normal", est: AdaptiveAcuity | None = None):
    """يشغّل مقدِّراً كاملاً. dist_err/scale_err كسريان: الحجم المعروض الفعلي يختلف عن المقصود فيزيح العتبة المقيسة بـ log10((1+dist)(1+scale))."""
    s = slope if slope is not None else rng.uniform(0.03, 0.09)
    lp = lapse if lapse is not None else rng.uniform(0.0, 0.05)
    shift = math.log10((1 + dist_err) * (1 + scale_err))               # حجم فعلي = المقصود × (1+err)
    a = est or AdaptiveAcuity(LO, HI)
    fast = 0
    while not a.done:
        x = a.next_size()
        if mode == "random":
            ok = rng.random() < 0.25
        else:
            ok = rng.random() < p_correct(x + shift, true_logmar, s=s, lapse=lp)
        if mode == "button_mash":
            ok = rng.random() < 0.25
            fast += 1
        a.update(x, ok)
    return a.result(), {"fast_fraction": fast / max(len(a.history), 1)}


def run(n: int = 300, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    cfg = load_cfg()
    truths = rng.uniform(-0.05, 1.0, n)
    rows = []
    for th in truths:
        r1, q1 = run_eye(th, rng)
        r2, _ = run_eye(th, rng)                                         # إعادة اختبار
        rows.append((th, r1, r2, q1))
    est = np.array([r["logmar"] for _, r, _, _ in rows])
    rep = np.array([r2["logmar"] for _, _, r2, _ in rows])
    tru = np.array([t for t, *_ in rows])
    d = est - tru
    out = {"n": n, "agreement": {"bias": float(d.mean()), "sd": float(d.std(ddof=1)), "loa": [float(d.mean() - 1.96 * d.std(ddof=1)), float(d.mean() + 1.96 * d.std(ddof=1))],
                                 "within_0.15": float((np.abs(d) <= 0.15).mean()), "median_abs_err": float(np.median(np.abs(d))),
                                 "repeat_coefficient": float(1.96 * (est - rep).std(ddof=1)),
                                 "mean_trials": float(np.mean([r["n_trials"] for _, r, _, _ in rows]))}}
    thr = cfg["impairment_logmar"]
    pos = [(t, decide_eye(r, q, cfg)["decision"]) for t, r, _, q in rows if t >= thr + 0.05]       # عتبة بهامش 0.05 فوق الحد (الحالات الواضحة)
    neg = [(t, decide_eye(r, q, cfg)["decision"]) for t, r, _, q in rows if t <= thr - 0.10]
    def rate(lst, what):
        k = sum(1 for _, x in lst if x == what)
        return {"rate": k / max(len(lst), 1), "wilson": list(wilson(k, len(lst))), "n": len(lst)}
    out["detection"] = {"impaired_refer": rate(pos, "refer"), "impaired_normal_FALSE": rate(pos, "normal"), "impaired_inconclusive": rate(pos, "inconclusive"),
                        "healthy_normal": rate(neg, "normal"), "healthy_refer_FALSE": rate(neg, "refer"), "healthy_inconclusive": rate(neg, "inconclusive")}
    # أخطاء المسافة والمعايرة
    sc = {}
    for name, de, se in [("distance_+5%", 0.05, 0.0), ("distance_-10%", -0.10, 0.0), ("screen_scale_+3%", 0.0, 0.03), ("combined_+8%", 0.05, 0.03)]:
        dd = []
        for th in truths[:120]:
            r, _ = run_eye(th, rng, dist_err=de, scale_err=se)
            dd.append(r["logmar"] - th)
        dd = np.array(dd)
        sc[name] = {"bias": float(dd.mean()), "loa": [float(dd.mean() - 1.96 * dd.std(ddof=1)), float(dd.mean() + 1.96 * dd.std(ddof=1))]}
    out["setup_errors"] = sc
    # خصومي: لا «سليم» أبداً
    adv = {}
    for mode in ("random", "button_mash"):
        res = []
        for _ in range(100):
            r, q = run_eye(0.0, rng, mode=mode)
            res.append(decide_eye(r, q, cfg)["decision"])
        adv[mode] = {k: res.count(k) / 100 for k in ("normal", "refer", "inconclusive")}
    out["adversarial"] = adv
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--out", default="reports/va_simulation.json")
    a = ap.parse_args()
    res = run(a.n)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
