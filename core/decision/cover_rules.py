"""قرار فحص التغطية (FR-17، المرحلة 4): سليم / إحالة / غير حاسم من حركة إعادة التثبيت المتكررة، بسبب مكتوب.

المقدار = أكبر حركة (ظاهرة: العين الأخرى عند التغطية؛ كامنة: المغطاة عند الكشف) عبر الأحداث المتكررة. «إحالة» فقط إن تجاوزت العتبة بوضوح خارج عدم اليقين
وتوافقت الأحداث؛ «سليم» فقط إن كانت كل الحركات دون العتبة بوضوح وكل عين مغطاة بما يكفي من الأحداث؛ وإلا «غير حاسم». الانحراف = −الحركة
(العين التي تتحرك نحو الأنف لتثبّت كانت منحرفة نحو الصدغ: exo). العتبات في configs/decision_v1.yaml (مسودة).
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["cover"]}


def decide_cover(agg: dict, covered_counts: dict, cfg: dict | None = None) -> dict:
    """agg من aggregate_events؛ covered_counts: عدد أحداث الغطاء لكل عين {OD: n, OS: n}."""
    cfg = cfg or load_cfg()
    thr, u = cfg["refer_pd"], cfg["movement_sigma_pd"]
    out = {"module": "cover", "unit": "prism_diopter", "versions": {"decision": cfg["version"], "status": cfg["status"]}, "covered_events": covered_counts}
    reasons = []
    if any(covered_counts.get(e, 0) < cfg["min_events_per_eye"] for e in ("OD", "OS")):
        return {**out, "value": None, "direction": None, "kind": None, "decision": "inconclusive",
                "reasons": [f"fewer than {cfg['min_events_per_eye']} cover events per eye {covered_counts} (decision.cover.min_events_per_eye)"]}
    cands = []
    for kind in ("manifest", "latent"):
        for eye, v in agg.get(kind, {}).items():
            if v["n_events"] < 2:
                continue
            n_in = v.get("n_inliers", v["n_events"])
            if n_in < max(2, math.ceil(0.6 * v["n_events"])) or v["spread"] > cfg["max_spread_pd"]:
                reasons.append(f"{kind} {eye}: events disagree (only {n_in} of {v['n_events']} within {cfg['max_spread_pd']} PD of the median)")
                cands.append({"kind": kind, "eye": eye, "amp": float("nan"), "bad": True})
                continue
            if v.get("outliers"):
                reasons.append(f"{kind} {eye}: {len(v['outliers'])} outlier event(s) excluded (movement far from the other events: head/hand motion?)")
            n, up = v["median"]
            dn, du = -n, -up                                          # الانحراف = −الحركة (نحو الأنف موجب)
            axis_h = abs(dn) >= abs(du)
            amp = abs(dn) if axis_h else abs(du)
            direction = (("eso" if dn > 0 else "exo") if axis_h else ("hyper" if du > 0 else "hypo"))
            cands.append({"kind": kind, "eye": eye, "amp": amp, "direction": direction, "n_events": v["n_events"], "bad": False})
    good = [c for c in cands if not c["bad"]]
    best = max(good, key=lambda c: c["amp"], default=None)
    out.update(candidates=[{k: (round(x, 2) if isinstance(x, float) else x) for k, x in c.items()} for c in cands])
    if best is None:
        return {**out, "value": None, "direction": None, "kind": None, "decision": "inconclusive", "reasons": reasons or ["no usable re-fixation movement measured"]}
    out.update(value=round(best["amp"], 2), direction=best["direction"], kind=best["kind"], eye=best["eye"])
    if best["amp"] - u >= thr and not any(c["bad"] for c in cands):
        decision = "refer"
        reasons.append(f"{best['kind']} {best['direction']} {best['amp']:.1f} PD (-u {u}) >= {thr} PD in {best['eye']} over {best['n_events']} events (decision.cover.refer_pd)")
    elif best["amp"] + u < thr and not any(c["bad"] for c in cands):
        decision = "normal"
        reasons.append(f"largest re-fixation movement {best['amp']:.1f}±{u} PD is below {thr} PD in all tested eyes")
    else:
        decision = "inconclusive"
        reasons.append(f"largest movement {best['amp']:.1f}±{u} PD is near the {thr} PD threshold or the events are inconsistent")
    out["decision"], out["reasons"] = decision, reasons
    return out
