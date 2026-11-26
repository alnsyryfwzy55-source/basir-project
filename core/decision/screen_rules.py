"""قرار اختبارَي الشاشة الجديدين (ADR-38): رؤية الألوان (أحمر/أخضر) وشبكة أمسلر. يفضّل «غير حاسم» (قاعدة 16). العتبات مسودة داخلية في configs/screen_tests_v1.yaml."""
from __future__ import annotations

from pathlib import Path

import yaml

CFG = Path(__file__).resolve().parents[2] / "configs" / "screen_tests_v1.yaml"
ANSWER_KEYS = ("wavy", "missing", "blurry", "no_center")


def load_cfg() -> dict:
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))


def decide_color(plan: list[dict], answers: dict, cfg: dict | None = None) -> dict:
    """plan: [{kind, number}] اللوحة 0 تحكم. answers: {index: 'نص الرقم' أو 'none'}."""
    c = (cfg or load_cfg())["color"]
    rg = [i for i, p in enumerate(plan) if p["kind"] != "control"]
    ctrl_ok = str(answers.get(0, "")).strip() == plan[0]["number"]
    right = [i for i in rg if str(answers.get(i, "")).strip() == plan[i]["number"]]
    answered = [i for i in rg if i in answers]
    out = {"module": "color_vision", "n_rg": len(rg), "correct": len(right), "control_ok": ctrl_ok, "answered": len(answered),
           "strong_missed": sum(1 for i in rg if plan[i]["kind"] == "strong" and i not in right)}
    if len(answered) < len(rg):
        return {**out, "decision": "inconclusive", "reasons": ["test not completed"]}
    if not ctrl_ok:
        return {**out, "decision": "inconclusive", "reasons": ["control plate not read: screen brightness, glasses or attention"]}
    if len(right) >= c["normal_min_correct"]:
        return {**out, "decision": "normal", "reasons": [f"{len(right)}/{len(rg)} red-green plates read (normal ≥ {c['normal_min_correct']})"]}
    if len(right) <= c["refer_max_correct"]:
        return {**out, "decision": "refer", "reasons": [f"{len(right)}/{len(rg)} red-green plates read (refer ≤ {c['refer_max_correct']})"]}
    return {**out, "decision": "inconclusive", "reasons": [f"{len(right)}/{len(rg)} between refer and normal thresholds"]}


def decide_amsler(eyes: dict, grid_n: int, cfg: dict | None = None) -> dict:
    """eyes: {'OD': {'marks': [[r,c],...], 'answers': {wavy, missing, blurry, no_center}}, 'OS': ...} (الغائب = لم تُختبر)."""
    per, centre = {}, grid_n // 2
    c = (cfg or load_cfg())["amsler"]
    for k in ("OD", "OS"):
        e = eyes.get(k)
        if not e:
            continue
        marks = e.get("marks") or []
        yes = [a for a in ANSWER_KEYS if (e.get("answers") or {}).get(a)]
        near = [m for m in marks if abs(m[0] - centre) <= c["central_cells"] and abs(m[1] - centre) <= c["central_cells"]]
        per[k] = {"marks": len(marks), "central_marks": len(near), "answers": yes, "decision": "refer" if (marks or yes) else "normal"}
    out = {"module": "amsler", "eyes": per, "grid_n": grid_n}
    if not per:
        return {**out, "decision": "inconclusive", "reasons": ["no eye tested"]}
    if any(v["decision"] == "refer" for v in per.values()):
        return {**out, "decision": "refer", "reasons": ["distortion, missing area or blur reported on the grid"]}
    if len(per) < 2:
        return {**out, "decision": "inconclusive", "reasons": ["only one eye tested"]}
    return {**out, "decision": "normal", "reasons": ["no distortion, missing area or blur in either eye"]}
