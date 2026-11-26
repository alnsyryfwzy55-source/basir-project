"""مُقيِّم بوابة مسار حدة البصر (ADR-22): لا يمرّر إلا مرجع لوحة ETDRS سريرية وعينة كافية، والحكم بحدّ الثقة 95% الأسوأ.

CSV: subject_id, eye, system_logmar, ref_logmar, system_decision, system_rep1..N. العتبات: حدود التوافق ±0.15 logMAR من المواصفة؛ العينة وحدّا الحساسية والنوعية
وعدم التكرارية افتراضات مسودة (المواصفة لا تحددها لهذا المسار) تُجمَّد مع الطبيب.
"""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from bench.stage2_gate import SEED, _agreement, _boot, _ci
from core.aggregation.intervals import wilson_interval

GATE = {"min_persons": 40, "min_eyes": 80, "min_impaired_persons": 15, "impaired_logmar": 0.3, "bias": 0.10, "loa": 0.15, "icc": 0.90, "icc_lb": 0.85,
        "repeat_cr": 0.20, "sens_lb": 0.85, "spec_lb": 0.85}
ACCEPTED_EVIDENCE = "clinical_etdrs_chart"


def evaluate(rows: list[dict], evidence: str = "unknown", gate: dict | None = None) -> dict:
    g = {**GATE, **(gate or {})}
    persons = sorted({r["subject_id"] for r in rows})
    ref = np.array([r["ref"] for r in rows]); sysv = np.array([r["system"] for r in rows])
    impaired_p = {r["subject_id"] for r in rows if r["ref"] >= g["impaired_logmar"]}
    out = {"n_persons": len(persons), "n_eyes": len(rows), "n_impaired_persons": len(impaired_p), "evidence_type": evidence, "gate": g}
    reasons = []
    if evidence != ACCEPTED_EVIDENCE:
        reasons.append(f"evidence type '{evidence}' is not '{ACCEPTED_EVIDENCE}': exploratory only, never a gate pass")
    if len(persons) < g["min_persons"] or len(rows) < g["min_eyes"] or len(impaired_p) < g["min_impaired_persons"]:
        reasons.append(f"sample too small: {len(persons)} persons (need {g['min_persons']}), {len(rows)} eyes (need {g['min_eyes']}), {len(impaired_p)} impaired (need {g['min_impaired_persons']})")
    by_p: dict = {}
    for r in rows:
        by_p.setdefault(r["subject_id"], []).append(r)
    fn = lambda rs: np.array(list(_agreement(np.array([x["system"] for x in rs]), np.array([x["ref"] for x in rs])).values()))
    pt = _agreement(sysv, ref)
    ci = {k: _ci(_boot(by_p, fn, np.random.default_rng(SEED)), i) for i, k in enumerate(("bias", "sd", "loa_lo", "loa_hi", "icc"))}
    out["agreement"] = {**pt, "ci95": ci}
    reps = [r["reps"] for r in rows if len(r.get("reps", [])) >= 2]
    if reps:
        sw = float(np.sqrt(np.mean([np.var(x, ddof=1) for x in reps])))
        out["repeatability"] = {"cr": float(1.96 * np.sqrt(2) * sw), "n_eyes": len(reps)}
    dec = [r.get("decision") for r in rows]
    if all(d in ("refer", "normal", "inconclusive") for d in dec):
        pdc = {p: ("refer" if any(r["decision"] == "refer" for r in by_p[p]) else "inconclusive" if any(r["decision"] == "inconclusive" for r in by_p[p]) else "normal") for p in persons}
        tp = sum(1 for p in persons if p in impaired_p and pdc[p] == "refer"); nc = len(impaired_p)
        tn = sum(1 for p in persons if p not in impaired_p and pdc[p] == "normal"); nh = len(persons) - nc
        out["detection"] = {"sens": tp / nc if nc else None, "sens_wilson95": wilson_interval(tp, nc) if nc else None, "spec": tn / nh if nh else None,
                            "spec_wilson95": wilson_interval(tn, nh) if nh else None, "inconclusive_rate": sum(v == "inconclusive" for v in pdc.values()) / len(persons)}
    c = {}
    ok = np.isfinite(ci["bias"][0])
    c["bias"] = bool(ok and max(abs(ci["bias"][0]), abs(ci["bias"][1])) <= g["bias"])
    c["loa"] = bool(ok and ci["loa_hi"][1] <= g["loa"] and ci["loa_lo"][0] >= -g["loa"])
    c["icc"] = bool(ok and pt["icc"] >= g["icc"] and ci["icc"][0] >= g["icc_lb"])
    c["repeatability"] = bool("repeatability" in out and out["repeatability"]["cr"] <= g["repeat_cr"])
    d = out.get("detection")
    c["sensitivity"] = bool(d and d["sens_wilson95"] and d["sens_wilson95"][0] >= g["sens_lb"])
    c["specificity"] = bool(d and d["spec_wilson95"] and d["spec_wilson95"][0] >= g["spec_lb"])
    out["checks"] = c
    out["passed"] = bool(all(c.values()) and not reasons)
    out["status"] = "not_evaluable" if reasons else ("passed" if out["passed"] else "failed")
    out["reasons"] = reasons + [f"check failed: {k}" for k, v in c.items() if not v]
    return out


def load_csv(path: str | Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            reps = [float(r[k]) for k in sorted(r) if k.startswith("system_rep") and r[k] not in ("", None)]
            rows.append({"subject_id": r["subject_id"], "eye": r["eye"], "system": float(r["system_logmar"]), "ref": float(r["ref_logmar"]),
                         "decision": (r.get("system_decision") or "").strip() or None, "reps": reps})
    return rows
