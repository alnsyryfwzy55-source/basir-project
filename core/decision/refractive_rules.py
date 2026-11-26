"""فحص أولي للخطأ الانكساري (مسار الأخطاء الانكسارية، ADR-24): مقارنة حدة العين بدون ثقب وبثقب (pinhole). الثقب يزيل أثر عدم التركيز، فتحسّن الحدة به يوحي بسبب انكساري.

ليس قياساً للانكسار ولا يعطي ديوبتر: هو إشارة فحص بحساسية معروفة محدودة (نحو 76% في دراسة مجتمعية)، فلا تُستنتج منه «لا خطأ» إلا حين تكون الحدة بلا ثقب جيدة أصلاً.
القرارات: likely_refractive (يوحي بسبب انكساري) / not_explained (حدة ضعيفة ولا تتحسن بالثقب فقد يكون السبب غير انكساري) / no_signal / inconclusive. العتبات في configs/decision_v1.yaml (مسودة).
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], "impaired_logmar": d["visual_acuity"]["impairment_logmar"], **d["refractive"]}


def _half(ci) -> float:
    return (ci[1] - ci[0]) / 2.0


def decide_refractive(plain: dict | None, pinhole: dict | None, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    out = {"module": "refractive_screen", "unit": "logMAR", "versions": {"decision": cfg["version"], "status": cfg["status"]}}
    if plain is None or pinhole is None:
        return {**out, "decision": "inconclusive", "reasons": ["both plain and pinhole measurements are required"]}
    if plain.get("limit") == "ceiling" or pinhole.get("limit") == "ceiling":
        return {**out, "decision": "inconclusive", "reasons": ["cannot resolve the largest optotype in one of the two tests"]}
    gain = plain["logmar"] - pinhole["logmar"]
    u = math.hypot(_half(plain["ci95"]), _half(pinhole["ci95"]))
    thr = cfg["pinhole_improve_logmar"]
    out.update(plain_logmar=plain["logmar"], pinhole_logmar=pinhole["logmar"], improvement_logmar=round(gain, 3), improvement_u=round(u, 3))
    if gain - u >= thr:
        return {**out, "decision": "likely_refractive", "reasons": [f"acuity improved {gain:.2f} logMAR (-u {u:.2f}) >= {thr} with a pinhole (decision.refractive.pinhole_improve_logmar)"]}
    if plain.get("limit") == "floor" or plain["ci95"][1] < cfg["good_acuity_logmar"]:
        return {**out, "decision": "no_signal", "reasons": [f"acuity without pinhole is already good ({plain['logmar']:.2f} logMAR); the test cannot exclude a small refractive error"]}
    if plain["ci95"][0] >= cfg["impaired_logmar"] and gain + u < thr:
        return {**out, "decision": "not_explained", "reasons": [f"acuity {plain['logmar']:.2f} logMAR is reduced and does not improve with a pinhole (gain {gain:.2f}±{u:.2f}): cause may not be refractive"]}
    return {**out, "decision": "inconclusive", "reasons": [f"improvement {gain:.2f}±{u:.2f} logMAR is near the {thr} threshold or acuity is borderline"]}
