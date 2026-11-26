"""مقيِّم بوابة المرحلة 2 (تدلي الجفن، MRD1): التوافق مع المرجع، ICC، التكرارية، عدم الدونية، والكشف، بفواصل ثقة على مستوى الشخص (قاعدة 5 و9).

    python -m bench.stage2_gate data.csv [--evidence clinical_ruler_two_examiners]

أعمدة CSV: subject_id, eye (OD/OS), system_mrd1_mm (وسيط عدة إطارات)، ref1_mrd1_mm، ref2_mrd1_mm، system_decision (refer/normal/inconclusive)،
واختيارياً system_rep1..N (قياسات النظام المتكررة لتكرارية الجلسات) وiris_color وlid_group للفئات الفرعية.
المنطق: المرجع = متوسط الفاحصَين. الحكم بحدّ الثقة الأسوأ لا بالقيمة النقطية. عيّنة أصغر من الحد، أو مرجع غير سريري ← «غير قابل للحكم» ولا اجتياز أبداً.
الحدود من docs/specification.md (مسودة، تجمّد مع الطبيب). الاستيراد من core.aggregation.intervals لـWilson.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

from core.aggregation.intervals import wilson_interval

GATE = {"min_persons": 40, "min_eyes": 80, "min_ptosis_persons": 15, "ptosis_ref_mm": 2.0, "bias_mm": 0.25, "loa_mm": 1.0, "icc": 0.90, "icc_lb": 0.85,
        "repeat_cr_mm": 0.5, "noninferiority_margin_mm": 0.25, "sens_lb": 0.85, "spec_lb": 0.85}   # عتبات الكشف: افتراض مسودة (المواصفة لا تحددها للمرحلة 2)
ACCEPTED_EVIDENCE = "clinical_ruler_two_examiners"
B = 2000
SEED = 1234


def icc_2_1(x: np.ndarray, y: np.ndarray) -> float:
    d = np.stack([x, y], 1); n, k = d.shape
    if n < 3:
        return float("nan")
    gm = d.mean()
    ms_r = k * ((d.mean(1) - gm) ** 2).sum() / (n - 1)
    ms_c = n * ((d.mean(0) - gm) ** 2).sum() / (k - 1)
    sse = ((d - d.mean(1, keepdims=True) - d.mean(0, keepdims=True) + gm) ** 2).sum()
    ms_e = sse / ((n - 1) * (k - 1))
    den = ms_r + (k - 1) * ms_e + k * (ms_c - ms_e) / n
    return float((ms_r - ms_e) / den) if den > 0 else float("nan")


def _agreement(sys_v: np.ndarray, ref: np.ndarray) -> dict:
    d = sys_v - ref
    bias, sd = float(d.mean()), float(d.std(ddof=1))
    return {"bias": bias, "sd": sd, "loa_lo": bias - 1.96 * sd, "loa_hi": bias + 1.96 * sd, "icc": icc_2_1(sys_v, ref)}


def _boot(rows_by_person: dict, fn, rng: np.random.Generator) -> np.ndarray:
    ids = list(rows_by_person)
    out = []
    for _ in range(B):
        pick = rng.integers(0, len(ids), len(ids))
        try:
            out.append(fn([r for i in pick for r in rows_by_person[ids[i]]]))
        except (ValueError, FloatingPointError):
            continue
    return np.array(out)


def _ci(a: np.ndarray, col: int | None = None):
    a = a if col is None else a[:, col]
    a = a[np.isfinite(a)]
    return (float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))) if len(a) > 50 else (float("nan"), float("nan"))


def evaluate(rows: list[dict], evidence: str = "unknown", gate: dict | None = None) -> dict:
    g = {**GATE, **(gate or {})}
    persons = sorted({r["subject_id"] for r in rows})
    ref = np.array([(r["ref1"] + r["ref2"]) / 2 for r in rows]); sysv = np.array([r["system"] for r in rows])
    is_ptosis_eye = ref <= g["ptosis_ref_mm"]
    ptosis_persons = {r["subject_id"] for r, p in zip(rows, is_ptosis_eye) if p}
    out = {"n_persons": len(persons), "n_eyes": len(rows), "n_ptosis_persons": len(ptosis_persons), "evidence_type": evidence, "gate": g}
    reasons = []
    if evidence != ACCEPTED_EVIDENCE:
        reasons.append(f"evidence type '{evidence}' is not '{ACCEPTED_EVIDENCE}': exploratory only, never a gate pass")
    if len(persons) < g["min_persons"] or len(rows) < g["min_eyes"] or len(ptosis_persons) < g["min_ptosis_persons"]:
        reasons.append(f"sample too small: {len(persons)} persons (need {g['min_persons']}), {len(rows)} eyes (need {g['min_eyes']}), "
                       f"{len(ptosis_persons)} ptosis persons (need {g['min_ptosis_persons']})")
    by_p: dict = {}
    for r in rows:
        by_p.setdefault(r["subject_id"], []).append(r)
    fn = lambda rs: np.array(list(_agreement(np.array([x["system"] for x in rs]), np.array([(x["ref1"] + x["ref2"]) / 2 for x in rs])).values()))
    pt = _agreement(sysv, ref)
    bt = _boot(by_p, fn, np.random.default_rng(SEED))
    ci = {k: _ci(bt, i) for i, k in enumerate(("bias", "sd", "loa_lo", "loa_hi", "icc"))}
    out["agreement"] = {**pt, "ci95": ci}
    ee = np.array([r["ref1"] for r in rows]) - np.array([r["ref2"] for r in rows])
    out["examiner_vs_examiner_loa_halfwidth_mm"] = float(1.96 * ee.std(ddof=1)) if len(rows) > 2 else None
    # تكرارية النظام (إن توفرت قياسات متكررة)
    reps = [r["reps"] for r in rows if len(r.get("reps", [])) >= 2]
    if reps:
        sw = lambda rs: float(np.sqrt(np.mean([np.var(x, ddof=1) for x in rs])))
        cr = 1.96 * np.sqrt(2) * sw(reps)
        bp = {}
        for r in rows:
            if len(r.get("reps", [])) >= 2:
                bp.setdefault(r["subject_id"], []).append(r["reps"])
        bcr = _boot({k: [{"reps": x} for x in v] for k, v in bp.items()}, lambda rs: np.array([1.96 * np.sqrt(2) * sw([y["reps"] for y in rs])]), np.random.default_rng(SEED))
        out["repeatability"] = {"cr_mm": float(cr), "ci95": _ci(bcr, 0), "n_eyes": len(reps)}
    # الكشف
    dec = [r.get("decision") for r in rows]
    if all(d in ("refer", "normal", "inconclusive") for d in dec):
        person_case = {p: (p in ptosis_persons) for p in persons}
        person_dec = {p: ("refer" if any(r["decision"] == "refer" for r in by_p[p]) else ("inconclusive" if any(r["decision"] == "inconclusive" for r in by_p[p]) else "normal")) for p in persons}
        tp = sum(1 for p in persons if person_case[p] and person_dec[p] == "refer"); n_case = sum(person_case.values())
        tn = sum(1 for p in persons if not person_case[p] and person_dec[p] == "normal"); n_ctrl = len(persons) - n_case
        out["detection"] = {"sens": tp / n_case if n_case else None, "sens_wilson95": wilson_interval(tp, n_case) if n_case else None, "n_cases": n_case,
                            "spec": tn / n_ctrl if n_ctrl else None, "spec_wilson95": wilson_interval(tn, n_ctrl) if n_ctrl else None, "n_controls": n_ctrl,
                            "inconclusive_rate": sum(d == "inconclusive" for d in person_dec.values()) / len(persons)}
    # الحكم بحدّ الثقة الأسوأ
    checks = {}
    checks["bias"] = (max(abs(ci["bias"][0]), abs(ci["bias"][1])) <= g["bias_mm"]) if np.isfinite(ci["bias"][0]) else False
    checks["loa"] = (ci["loa_hi"][1] <= g["loa_mm"] and ci["loa_lo"][0] >= -g["loa_mm"]) if np.isfinite(ci["loa_hi"][1]) else False
    checks["icc"] = (pt["icc"] >= g["icc"] and ci["icc"][0] >= g["icc_lb"]) if np.isfinite(ci["icc"][0]) else False
    checks["repeatability"] = ("repeatability" in out and out["repeatability"]["ci95"][1] <= g["repeat_cr_mm"])
    w_ee = out["examiner_vs_examiner_loa_halfwidth_mm"]
    checks["noninferiority"] = bool(w_ee is not None and np.isfinite(ci["sd"][1]) and 1.96 * ci["sd"][1] <= w_ee + g["noninferiority_margin_mm"])
    d = out.get("detection")
    checks["sensitivity"] = bool(d and d["sens_wilson95"] and d["sens_wilson95"][0] >= g["sens_lb"])
    checks["specificity"] = bool(d and d["spec_wilson95"] and d["spec_wilson95"][0] >= g["spec_lb"])
    out["checks"] = checks
    out["passed"] = bool(all(checks.values()) and not reasons)
    out["status"] = "not_evaluable" if reasons else ("passed" if out["passed"] else "failed")
    out["reasons"] = reasons + [f"check failed: {k}" for k, v in checks.items() if not v]
    return out


def load_csv(path: str | Path) -> list[dict]:
    rows = []
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            reps = [float(r[k]) for k in sorted(r) if k.startswith("system_rep") and r[k] not in ("", None)]
            rows.append({"subject_id": r["subject_id"], "eye": r["eye"], "system": float(r["system_mrd1_mm"]), "ref1": float(r["ref1_mrd1_mm"]), "ref2": float(r["ref2_mrd1_mm"]),
                         "decision": (r.get("system_decision") or "").strip() or None, "reps": reps})
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("csv"); ap.add_argument("--evidence", default="unknown"); a = ap.parse_args()
    res = evaluate(load_csv(a.csv), a.evidence)
    print(json.dumps(res, indent=1, ensure_ascii=False, default=float))
    sys.exit(0 if res["passed"] else 1)
