"""موثوقية قرار الحول الظاهر تحت ضجيج القياس (مونت كارلو، مرحلة 3، اصطناعي فقط، ADR-20).

يولّد انحرافاً حقيقياً معروفاً (أحادي أو متماثل، أفقي) ويحقن ضجيجاً في متجهي العينين بالملم، ثم يمرّره في measure_deviation وdecide_tropia الحقيقيتين.
يبلّغ لكل انحراف وضجيج: نسبة «سليم» و«إحالة» و«غير حاسم». الخطر الأكبر «سليم» لانحراف ≥ العتبة (سليم خاطئ) ولا يُقبل أن يتجاوز حداً صغيراً.
الحقيقة المرجعية هنا نموذجية (معايرة اصطناعية نفسها تولّد وتقرأ) فالنتائج حد أعلى لأداء القرار لا ادعاء سريري.

    python -m bench.decision_reliability [--n 400] [--out reports/decision_reliability.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from core.decision.tropia_rules import decide_tropia, load_cfg
from core.geometry.hirschberg import load_calibration
from core.modules.tropia import measure_deviation

PPM = 20.0


def _inv(ax, pd):
    v = np.linspace(-2.5, 2.5, 2001)
    y = np.array([ax.pd(x) for x in v])
    o = np.argsort(y)                                        # المعامل a1 سالب (المتجه يعاكس الدوران): الاستيفاء يحتاج محوراً متزايداً
    return float(np.interp(pd, y[o], v[o]))


def run(n=400, seed=0, sigma_px_list=(0.5, 1.0, 2.0, 3.0), true_pd_list=(0, 2, 4, 6, 8, 10, 14, 20), sigma_cfg_px=None):
    cal = load_calibration()
    cfg = {**load_cfg(), "kappa_prior_deg": 0.0, "kappa_sd_deg": 0.0, "hirschberg_rel_sd": 0.0}      # العالم الاصطناعي بلا زاوية كابا ولا تفاوت معامل (ADR-26)
    sg = sigma_cfg_px or cfg["vector_sigma_px"]
    rng = np.random.default_rng(seed)
    out = []
    for sp in sigma_px_list:
        for kind in ("unilateral", "symmetric"):
            for pd in true_pd_list:
                cnt = {"normal": 0, "refer": 0, "inconclusive": 0}
                for _ in range(n):
                    # انحراف أفقي exo: OS يدور pd (أحادي) أو كلٌّ نصفه (متماثل)
                    r_od, r_os = (0.0, pd) if kind == "unilateral" else (-pd / 2, pd / 2)
                    vx_od, vx_os = _inv(cal["OD"].x, r_od), _inv(cal["OS"].x, r_os)
                    e = rng.normal(0, sp / PPM, 4)
                    dev = measure_deviation((vx_od + e[0], e[1]), (vx_os + e[2], e[3]), cal["OD"], cal["OS"], PPM, sg, sg)
                    cnt[decide_tropia(dev, cfg)["decision"]] += 1
                out.append({"noise_px": sp, "kind": kind, "true_pd": pd, **{k: v / n for k, v in cnt.items()}})
    return {"config": {"refer_pd": cfg["refer_pd"], "sigma_cfg_px": sg, "n": n}, "cells": out}


def summarize(res):
    thr = res["config"]["refer_pd"]
    fn = [c for c in res["cells"] if c["true_pd"] >= thr and c["kind"] == "unilateral"]
    return {"max_false_normal_unilateral_ge_thr": max(c["normal"] for c in fn),
            "max_false_refer_below_4pd": max(c["refer"] for c in res["cells"] if c["true_pd"] <= 4)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=400)
    ap.add_argument("--out", default="reports/decision_reliability.json")
    a = ap.parse_args()
    res = run(a.n)
    res["summary"] = summarize(res)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    for c in res["cells"]:
        if c["noise_px"] in (1.0, 3.0):
            print(f"noise {c['noise_px']} {c['kind']:10s} {c['true_pd']:>3} PD  normal {c['normal']:.2f} refer {c['refer']:.2f} inc {c['inconclusive']:.2f}")
    print(res["summary"])
