"""إجماع عدة صور من جلسة واحدة في نتيجة واحدة لكل فحص (FR-17، ADR-34).

القاعدة تميل إلى «غير حاسم» (قاعدة 16، NFR-05):
- صور صالحة أقل من الحد الأدنى ← كل شيء غير حاسم.
- «إحالة» فقط إذا كانت نسبة صور الإحالة ≥ refer_fraction (وصورتان على الأقل).
- «لا مؤشر» فقط إذا اتفقت كل الصور عليه.
- أي تباين آخر ← غير حاسم.
الصورة الممثّلة (للرسم والقيمة) أحدّ صورة ذات مستوى مطابق للإجماع.
"""
from __future__ import annotations

from core.decision.exam_density import NOT_MEASURED_MSG
from core.report.plain_text import overall_for

UNSURE_MSG = "تباينت النتائج بين الصور، فلا يُحسم. أعد التصوير بثبات وإضاءة جيدة."


def consensus_items(per_shot: list[dict], min_valid: int, refer_fraction: float = 0.5) -> dict:
    """per_shot: [{shot_id, sharpness, items:[...]}, ...] لصور صالحة فقط. يرجع {items, overall, n_valid, representative}."""
    n = len(per_shot)
    if n < min_valid:
        return {"items": [], "n_valid": n, "representative": None,
                "overall": {"level": "unsure", "title": "النتيجة غير حاسمة", "message": f"عدد الصور الصالحة {n} أقل من الحد الأدنى {min_valid}. أكمل التصوير."}}
    keys: list[str] = []
    for s in per_shot:
        for it in s["items"]:
            if it["key"] not in keys:
                keys.append(it["key"])
    items = []
    rep_votes: dict[str, int] = {}
    for key in keys:
        rows = [(s, next((i for i in s["items"] if i["key"] == key), None)) for s in per_shot]
        have = [(s, i) for s, i in rows if i is not None]
        levels = [i["level"] for _, i in have]
        capped = all(i.get("capped") for _, i in have)
        if len(have) < min_valid:
            lv, msg = "unsure", NOT_MEASURED_MSG
        elif levels.count("refer") >= 2 and levels.count("refer") / len(levels) >= refer_fraction:
            lv, msg = "refer", None
        elif all(x == "ok" for x in levels) or (all(x in ("ok", "unsure") for x in levels) and capped):
            lv, msg = ("unsure" if capped else "ok"), None
        elif all(x == "unsure" for x in levels):
            lv, msg = "unsure", None                                              # اتفقت الصور على «غير حاسم»: يُعرض سبب النواة نفسه
        else:
            lv, msg = "unsure", UNSURE_MSG
        cand = [(s, i) for s, i in have if i["level"] == lv] or have
        s_rep, i_rep = max(cand, key=lambda t: t[0].get("sharpness", 0))
        rep_votes[s_rep["shot_id"]] = rep_votes.get(s_rep["shot_id"], 0) + 1
        out = {**i_rep, "level": lv, "capped": capped and lv == "unsure"}
        if msg:
            out["message"], out["value"] = msg, None
        out["details"] = {**i_rep.get("details", {}), "per_shot": [{"shot_id": s["shot_id"], "level": i["level"], "value": i.get("value")} for s, i in have],
                          "votes": {k: levels.count(k) for k in ("ok", "refer", "unsure")}}
        items.append(out)
    rep = max(rep_votes, key=rep_votes.get) if rep_votes else None
    return {"items": items, "n_valid": n, "representative": rep, "overall": overall_for(items)}
