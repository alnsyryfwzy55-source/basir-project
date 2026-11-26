"""القرار الموحد للجلسة (FR-17): سليم / إحالة / غير حاسم، من قرارات الوحدات، بسبب مكتوب لكل قرار.

قواعد الأمان (قاعدة 16 وNFR-05): «إحالة» إن أحالت أي وحدة؛ «سليم» فقط إن كانت كل الوحدات المطلوبة «سليم» ولم تُتخطَّ ولا واحدة منها
وفحص التغطية (إن كان مطلوباً) أُجري وكان صالحاً؛ غير ذلك «غير حاسم». الإحالة الجزئية تُذكر مع الوحدات غير الحاسمة حتى لا تُخفى.
"""
from __future__ import annotations

from pathlib import Path

import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["session"]}


def _dec(m: dict | None) -> str:
    if not isinstance(m, dict) or "skipped" in m:
        return "skipped"
    if m.get("insufficient_data"):
        return "inconclusive"
    return m.get("decision", "informational" if "decision" not in m else "inconclusive")


def decide_session(modules: dict, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    decisive = [k for k in modules if k not in cfg["informational"] and k != "anisocoria_info"]
    states = {k: _dec(modules[k]) for k in decisive}
    refer = [k for k, s in states.items() if s == "refer"]
    reasons: list[str] = []
    for k in refer:
        reasons += [f"{k}: {r}" for r in modules[k].get("reasons", [])] or [f"{k}: refer"]
    if refer:
        weak = [k for k, s in states.items() if s in ("inconclusive", "skipped") and k in cfg["required_for_normal"]]
        if weak:
            reasons.append("not yet conclusive: " + ", ".join(weak))
        return {"decision": "refer", "referring_modules": refer, "module_states": states, "reasons": reasons, "versions": {"decision": cfg["version"], "status": cfg["status"]}}
    required = list(cfg["required_for_normal"]) + (["cover"] if cfg["cover_required_for_normal"] else [])
    missing = [k for k in required if states.get(k) != "normal"]
    if not missing:
        others = [k for k, s in states.items() if k not in required and s == "inconclusive"]
        if others:
            return {"decision": "inconclusive", "referring_modules": [], "module_states": states,
                    "reasons": ["required modules normal, but inconclusive: " + ", ".join(others)], "versions": {"decision": cfg["version"], "status": cfg["status"]}}
        return {"decision": "normal", "referring_modules": [], "module_states": states, "reasons": ["all required modules normal: " + ", ".join(required)],
                "versions": {"decision": cfg["version"], "status": cfg["status"]}}
    for k in missing:
        s = states.get(k, "skipped")
        reasons.append(f"{k}: {s}" + (f" ({'; '.join(modules[k].get('reasons', []))})" if isinstance(modules.get(k), dict) and modules[k].get("reasons") else ""))
    return {"decision": "inconclusive", "referring_modules": [], "module_states": states, "reasons": reasons, "versions": {"decision": cfg["version"], "status": cfg["status"]}}
