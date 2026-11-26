"""قرار حدة البصر (مسار حدة البصر، ADR-22): سليم / إحالة / غير حاسم لكل عين وللزوج، بسبب مكتوب. العتبات مسودة في configs/decision_v1.yaml.

«سليم» فقط إن كان الحد الأعلى لفاصل 95% دون العتبة، وعدد التجارب كافٍ، وجودة الجلسة سليمة، ولم يُلمَس أرضية الشاشة بما يجعل القياس غير مؤكد
(الأرضية تعني «أفضل من الحد»، وهي سليمة). «إحالة» إن كان الحد الأدنى فوق العتبة أو لم تُرَ أكبر رمز (سقف)، أو إن كان الحد الأدنى لفرق العينين ≥ حد السطرين.
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["visual_acuity"]}


def decide_eye(res: dict | None, quality: dict | None, cfg: dict) -> dict:
    out = {"module": "visual_acuity", "unit": "logMAR", "versions": {"decision": cfg["version"], "status": cfg["status"]}}
    if res is None:
        return {**out, "value": None, "decision": "inconclusive", "reasons": ["no measurement"]}
    q = quality or {}
    out.update(value=res["logmar"], ci95=res["ci95"], n_trials=res["n_trials"], limit=res["limit"])
    reasons = []
    if res["n_trials"] < cfg["min_trials"]:
        return {**out, "decision": "inconclusive", "reasons": [f"only {res['n_trials']} trials < {cfg['min_trials']}"]}
    if q.get("fast_fraction", 0.0) > cfg["max_fast_fraction"]:
        return {**out, "decision": "inconclusive", "reasons": [f"{q['fast_fraction']:.0%} of answers faster than {cfg['fast_response_ms']} ms (guessing)"]}
    if abs(q.get("distance_error", 0.0)) > cfg["distance_tolerance"]:
        return {**out, "decision": "inconclusive", "reasons": [f"viewing distance off by {q['distance_error']:.0%} > {cfg['distance_tolerance']:.0%}"]}
    lo, hi = res["ci95"]
    thr = cfg["impairment_logmar"]
    if res["limit"] == "ceiling":
        return {**out, "decision": "refer", "reasons": ["cannot resolve the largest optotype (severe impairment or non-cooperation)"]}
    if res["limit"] == "floor":
        return {**out, "decision": "normal", "reasons": [f"better than the smallest optotype the screen can draw safely ({res['logmar']:.2f} logMAR)"]}
    if hi - lo > cfg["max_ci_width_logmar"]:
        return {**out, "decision": "inconclusive", "reasons": [f"95% interval {hi - lo:.2f} wider than {cfg['max_ci_width_logmar']} logMAR"]}
    if lo >= thr:
        return {**out, "decision": "refer", "reasons": [f"{res['logmar']:.2f} logMAR (CI lower {lo:.2f}) >= {thr} (decision.visual_acuity.impairment_logmar)"]}
    if hi < thr:
        return {**out, "decision": "normal", "reasons": [f"{res['logmar']:.2f} logMAR (CI upper {hi:.2f}) < {thr}"]}
    reasons.append(f"CI [{lo:.2f}, {hi:.2f}] straddles the {thr} logMAR threshold")
    return {**out, "decision": "inconclusive", "reasons": reasons}


def decide_pair(od: dict | None, os_: dict | None, qod: dict | None = None, qos: dict | None = None, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    d_od, d_os = decide_eye(od, qod, cfg), decide_eye(os_, qos, cfg)
    states = (d_od["decision"], d_os["decision"])
    reasons = [f"OD: {r}" for r in d_od["reasons"]] + [f"OS: {r}" for r in d_os["reasons"]]
    refer_inter = False
    if od and os_ and None not in (d_od.get("ci95"), d_os.get("ci95")):
        diff = abs(od["logmar"] - os_["logmar"])
        u = math.hypot((od["ci95"][1] - od["ci95"][0]) / 2, (os_["ci95"][1] - os_["ci95"][0]) / 2)
        if diff - u >= cfg["interocular_refer_logmar"]:
            refer_inter = True
            reasons.append(f"interocular difference {diff:.2f} logMAR (-{u:.2f}) >= {cfg['interocular_refer_logmar']}")
    if "refer" in states or refer_inter:
        dec = "refer"
    elif states == ("normal", "normal"):
        dec = "normal"
    else:
        dec = "inconclusive"
    return {"module": "visual_acuity", "decision": dec, "OD": d_od, "OS": d_os, "reasons": reasons}
