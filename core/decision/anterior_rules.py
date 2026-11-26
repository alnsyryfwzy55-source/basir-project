"""قرار احمرار الملتحمة وارتفاع الجفن العلوي من قياسات العينين (FR-17). يفضّل «غير حاسم» (قاعدة 16). العتبات من configs/anterior_v1.yaml."""
from __future__ import annotations

from core.modules.anterior import load_cfg

VERSION = {"decision": "anterior_v1", "status": "DRAFT_NOT_FROZEN"}


def decide_redness(od: dict | None, os_: dict | None, cfg: dict | None = None) -> dict:
    """od/os_: ناتج redness_index لكل عين (أو None)."""
    cfg = cfg or load_cfg()
    c = cfg["redness"]
    vals = {k: v["index"] for k, v in (("OD", od), ("OS", os_)) if v and v.get("ok")}
    out = {"module": "redness", "unit": "index", "versions": VERSION, "index": vals}
    if not vals:
        return {**out, "decision": "inconclusive", "reasons": ["sclera not measurable in either eye"]}
    mx = max(vals.values())
    diff = abs(vals["OD"] - vals["OS"]) if len(vals) == 2 else None
    out["asymmetry"] = diff
    if mx >= c["refer_index"] or (diff is not None and diff >= c["refer_asymmetry"]):
        side = max(vals, key=vals.get)
        return {**out, "decision": "refer", "worse_eye": side, "reasons": [f"redness index {mx:.1f} (refer ≥ {c['refer_index']}) or asymmetry {diff if diff is not None else 0:.1f} (refer ≥ {c['refer_asymmetry']})"]}
    if len(vals) < 2 or mx >= c["unsure_index"] or (diff is not None and diff >= c["unsure_asymmetry"]):
        return {**out, "decision": "inconclusive", "reasons": [f"redness index {mx:.1f} between {c['unsure_index']} and {c['refer_index']}, or one eye measurable"]}
    return {**out, "decision": "normal", "reasons": [f"redness index {mx:.1f} below {c['unsure_index']} and eyes symmetric"]}


def decide_lid_height(od: dict | None, os_: dict | None, cfg: dict | None = None) -> dict:
    """od/os_: ناتج lid_coverage لكل عين. انكماش واضح = الجفن عند الحوف أو فوقه بعد طرح عدم اليقين."""
    cfg = cfg or load_cfg()
    c = cfg["lid_height"]
    ev = {k: v for k, v in (("OD", od), ("OS", os_)) if v and v.get("ok")}
    out = {"module": "lid_height", "unit": "mm", "versions": VERSION, "cover_mm": {k: v["cover_mm"] for k, v in ev.items()}}
    if not ev:
        return {**out, "decision": "inconclusive", "reasons": ["lid margin or limbus not measurable"]}
    clear = [k for k, v in ev.items() if v["cover_mm"] + v["u_mm"] <= c["retraction_cover_mm"]]
    unsure = [k for k, v in ev.items() if v["cover_mm"] - v["u_mm"] <= c["retraction_cover_mm"] < v["cover_mm"] + v["u_mm"]]
    if clear:
        return {**out, "decision": "refer", "eyes": clear, "reasons": [f"upper lid at or above limbus (scleral show) in {', '.join(clear)}"]}
    if unsure or len(ev) < 2:
        return {**out, "decision": "inconclusive", "reasons": ["lid margin near the limbus within uncertainty, or one eye measurable"]}
    return {**out, "decision": "normal", "reasons": ["upper lid covers the superior iris in both eyes"]}
