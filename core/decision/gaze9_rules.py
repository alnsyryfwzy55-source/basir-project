"""قرار اتجاهات النظر التسعة (FR-17، المرحلة 5): غير متماثل / سليم / غير حاسم من مدى الانحراف عبر الاتجاهات، بسبب مكتوب.

«إحالة» (عدم تماثل) فقط إن تجاوز المدى الأفقي أو العمودي العتبة (10 درجات منشور) **بوضوح خارج عدم اليقين**. «سليم» فقط إن كان المداءان دون العتبة بوضوح وكانت
الاتجاهات المقيسة ≥ min_positions وتتضمن الأمامي. وإلا «غير حاسم». نمط A/V يُبلَّغ بوصفه علامة وصفية لا سبباً. العتبات في configs/decision_v1.yaml (مسودة).
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

from core.modules.gaze9 import asymmetry

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["gaze9"]}


def decide_gaze9(dev: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    thr = cfg["asymmetry_refer_pd"]
    out = {"module": "gaze9", "unit": "prism_diopter", "versions": {"decision": cfg["version"], "status": cfg["status"]}, "positions_measured": sorted(dev)}
    if "primary" not in dev or len(dev) < cfg["min_positions"]:
        return {**out, "value": None, "decision": "inconclusive",
                "reasons": [f"only {len(dev)} of 9 gaze positions measured, primary {'present' if 'primary' in dev else 'missing'} (decision.gaze9.min_positions={cfg['min_positions']})"]}
    a = asymmetry(dev)
    ur = math.sqrt(2) * max(v["u"] for v in dev.values())                       # عدم يقين الفرق بين اتجاهين = hypot(u_i,u_j) ≈ √2·u
    out.update({k: (round(v, 2) if isinstance(v, float) else v) for k, v in a.items()}, range_u_pd=round(ur, 2),
               per_position={k: {"H": round(v["H"], 2), "V": round(v["V"], 2)} for k, v in dev.items()})
    rng = max(a["range_h_pd"], a["range_v_pd"])
    out["value"] = round(rng, 2)
    udm = a.get("up_minus_down_h_pd")
    u_pat = math.sqrt(2.0 / 3.0) * max(v["u"] for v in dev.values())             # متوسط ثلاثة اتجاهات لكل صف يقلّل عدم اليقين
    pattern = udm is not None and abs(udm) - u_pat >= cfg["pattern_pd"]
    if pattern:
        out["pattern"] = "V" if udm > 0 else "A"
    reasons = []
    refer_h = a["range_h_pd"] - ur >= thr
    refer_v = a["range_v_pd"] - ur >= thr
    if refer_h or refer_v or pattern:
        decision = "refer"
        if refer_h:
            reasons.append(f"horizontal deviation varies by {a['range_h_pd']:.1f} PD across gaze (-u {ur:.1f}) >= {thr} PD: max at {a['h_max_at']}, min at {a['h_min_at']} (decision.gaze9.asymmetry_refer_pd)")
        if refer_v:
            reasons.append(f"vertical deviation varies by {a['range_v_pd']:.1f} PD across gaze (-u {ur:.1f}) >= {thr} PD: max at {a['v_max_at']}, min at {a['v_min_at']} (decision.gaze9.asymmetry_refer_pd)")
        if pattern:
            reasons.append(f"{out['pattern']}-pattern: horizontal deviation differs by {udm:.1f} PD (-u {u_pat:.1f}) between the upgaze and downgaze rows >= {cfg['pattern_pd']} PD (decision.gaze9.pattern_pd)")
    elif rng + ur >= thr:
        decision = "inconclusive"
        reasons.append(f"asymmetry {rng:.1f}±{ur:.1f} PD is near the {thr} PD threshold")
    else:
        decision = "normal"
        reasons.append(f"horizontal range {a['range_h_pd']:.1f} PD and vertical range {a['range_v_pd']:.1f} PD (±{ur:.1f}) are below {thr} PD across {len(dev)} gaze positions")
    out["decision"], out["reasons"] = decision, reasons
    return out
