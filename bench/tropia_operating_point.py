"""مقارنة قاعدة الحول الحالية (عدم يقين لكل شخص) بقاعدة «نقطة تشغيل» على المحاكاة نفسها (E1، ليست بيانات سريرية).

القاعدة المقترحة: بعد طرح كابا المتوقعة، إحالة إن |H| ≥ عتبة + هامش، و«لا مؤشر» إن |H| < عتبة − هامش، وغير ذلك غير حاسم؛ والهامش هو تكرارية القياس فقط
(كابا الفردية تُحسب في اختيار العتبة لا في كل قرار)، كما تفعل كاشفات الصورة الواحدة المنشورة. يُطبَّق الحول الظاهر كما في المحاكاة السابقة (bench/tropia_nuisance.py).

    python -m bench.tropia_operating_point [--n 4000] [--margins 1,2,3]
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from bench import tropia_nuisance as tn
from core.decision.tropia_rules import decide_tropia, load_cfg
from core.modules.tropia import measure_deviation


def op_decide(pop, cfg, margin, ppm=None, sigma_px=None):
    thr, k_pd = cfg["refer_pd"], cfg.get("kappa_prior_deg", 0.0) * tn.PD_PER_DEG
    cnt = {"normal": 0, "refer": 0, "inconclusive": 0}
    for od, os_ in pop:
        d = measure_deviation(od, os_, tn.CAL["OD"], tn.CAL["OS"], ppm or tn.PPM, sigma_px or cfg["vector_sigma_px"], sigma_px or cfg["vector_sigma_px"])
        h, v = d.horizontal_pd - 2.0 * k_pd, d.vertical_pd
        m = max(abs(h), abs(v))
        cnt["refer" if m >= thr + margin else "normal" if m < thr - margin else "inconclusive"] += 1
    return {k: round(x / len(pop), 3) for k, x in cnt.items()}


def run(n=4000, margins=(1.0, 2.0, 3.0), seed=0):
    cfg = load_cfg()
    rng = np.random.default_rng(seed)
    central = dict(mu_kappa=3.5, sd_inter=1.0, sd_ratio=0.2, sd_v=3.0, sd_c=2.0)
    out = {"thr_pd": cfg["refer_pd"], "assumptions": central, "note": "اصطناعي E1؛ نظر بعيد وكابا وهيرشبرغ بافتراضات bench/tropia_nuisance.py"}
    pops = {"healthy": tn.population(n, rng, **central)}
    for t in (6, 8, 10, 15, 20, 30):
        pops[f"tropia_{t}PD"] = tn.population(n // 2, rng, **central, t_pd=t)
    out["current_rule"] = {k: tn.decide_current(p, cfg) for k, p in pops.items()}
    for m in margins:
        out[f"operating_point_margin_{m}"] = {k: op_decide(p, cfg, m) for k, p in pops.items()}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=4000)
    ap.add_argument("--margins", default="1,2,3")
    a = ap.parse_args()
    print(json.dumps(run(a.n, tuple(float(x) for x in a.margins.split(","))), indent=1, ensure_ascii=False))
