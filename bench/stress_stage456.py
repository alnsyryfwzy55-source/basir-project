"""اختبار إجهاد مستقل لمراحل 4 و5 و6 على تسلسلات اصطناعية: ضجيج، معدل إطارات، رمش، فقد بيانات.

    python -m bench.stress_stage456 [--out reports/stress_stage456.json]

اصطناعي فقط: لا يثبت أداءً على بشر. يقيس الأمان: «سليم» خاطئ (يفوّت مرضاً) و«إحالة» خاطئة (لسليم).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from core.decision.cover_rules import decide_cover
from core.decision.gaze9_rules import decide_gaze9
from core.geometry.hirschberg import load_calibration, load_calibration_2d
from core.modules.cover import aggregate_events, analyze_event, detect_cover_events
from core.modules.gaze9 import deviation_by_position, window_vectors
from core.modules.nystagmus import analyze_nystagmus
from synthetic import cover_sequence, gaze9_sequence, physio_sequences

CAL, CAL2 = load_calibration(), load_calibration_2d()
N = 30


def _rot(seq):
    return {e: np.stack([[CAL[e].x.pd(x) if not np.isnan(x) else np.nan for x in seq["vec_mm"][e][:, 0]],
                         [CAL[e].y.pd(y) if not np.isnan(y) else np.nan for y in seq["vec_mm"][e][:, 1]]], 1) for e in ("OD", "OS")}


def cover_case(kind, d_pd, fps, noise, blinks, seed):
    s = cover_sequence.simulate(kind, "OD", d_pd, 0.0, fps, 3, noise, blinks, seed)
    ev = detect_cover_events(s["visible"]["OD"], s["visible"]["OS"], fps)
    agg = aggregate_events([analyze_event(e, _rot(s), fps) for e in ev])
    counts = {e: sum(x.eye == e for x in ev) for e in ("OD", "OS")}
    return decide_cover(agg, counts)["decision"]


def tally(f, n=N):
    c = {"normal": 0, "refer": 0, "inconclusive": 0}
    for i in range(n):
        c[f(i)] += 1
    return {k: round(v / n, 3) for k, v in c.items()}


def main(out):
    R = {"n_per_cell": N, "note": "اصطناعي فقط؛ لا ادعاء سريري", "cover": [], "nystagmus": [], "gaze9": []}
    for fps in (30.0, 60.0):
        for noise in (1.0, 2.5):
            for kind, d, blinks in (("normal", 0.0, 4), ("normal", 0.0, 12), ("latent", -14.0, 4), ("manifest", -15.0, 4), ("manifest", 12.0, 8)):
                r = tally(lambda i: cover_case(kind, d, fps, noise, blinks, 100 + i))
                R["cover"].append({"fps": fps, "noise_px": noise, "kind": kind, "pd": d, "blinks": blinks, **r})
    for fps in (30.0, 60.0):
        for noise in (1.0, 2.5):
            for freq, amp in ((0.0, 0.0), (3.0, 4.0), (5.0, 3.0), (2.0, 6.0), (3.0, 1.2)):
                def f(i):
                    s = physio_sequences.nystagmus_sequence(freq, amp, "horizontal", "pendular", fps, 10.0, noise, seed=200 + i)
                    return analyze_nystagmus(s["rot"]["OD"], s["rot"]["OS"], fps)["decision"]
                R["nystagmus"].append({"fps": fps, "noise_px": noise, "freq_hz": freq, "amp_pd": amp, **tally(f)})
    for noise in (1.0, 2.5):
        for name, h, v in (("orthophoria", {}, {}), ("abduction_deficit_14", {"image_right": 14.0}, {}), ("V_pattern_15", {"up": 15.0, "up_image_right": 15.0, "up_image_left": 15.0}, {}), ("hypertropia_up_left_18", {}, {"up_image_left": 18.0})):
            def g(i):
                s = gaze9_sequence.simulate(h_exo_pd=h, v_hyper_pd=v, fps=60.0, noise_px=noise, seed=300 + i)
                w = window_vectors(s["t_s"], s["vec_mm"]["OD"], s["vec_mm"]["OS"], s["steps"], 60.0)
                return decide_gaze9(deviation_by_position(w, CAL2, s["px_per_mm"], 3.0))["decision"]
            R["gaze9"].append({"noise_px": noise, "case": name, **tally(g)})
    Path(out).write_text(json.dumps(R, ensure_ascii=False, indent=1), encoding="utf-8")
    for sec in ("cover", "nystagmus", "gaze9"):
        print("==", sec)
        for r in R[sec]:
            print({k: v for k, v in r.items()})


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="reports/stress_stage456.json")
    main(ap.parse_args().out)
