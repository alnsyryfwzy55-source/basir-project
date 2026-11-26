"""FR-17/ADR-50: كثافة الدقة لكل فحص — B تدخل الجفن والاحمرار ولا تدخل الانحراف، والرسالة تقول كم يقرّب، والحكم العام يشرح السبب."""
from core.decision import exam_density as ed
from core.decision.shots_consensus import consensus_items
from core.report.plain_text import _message, overall_for

CFG = ed.load_cfg()


def item(key, level="ok", **kw):
    return {"key": key, "title": ed.TITLES[key], "level": level, "value": None, "message": "", "details": {}, **kw}


def shots(tier, n=3):
    return [{"shot_id": str(i), "sharpness": 50.0, "items": ed.filter_items([item("ptosis"), item("lidheight"), item("tropia"), item("redness")], tier, CFG)} for i in range(n)]


def test_tier_b_keeps_lid_and_redness_but_drops_tropia():
    keys = [i["key"] for i in ed.filter_items([item("ptosis"), item("lidheight"), item("tropia"), item("redness"), item("anisocoria")], "B", CFG)]
    assert keys == ["ptosis", "lidheight", "redness"]
    assert len(ed.filter_items([item("tropia")], "A", CFG)) == 1


def test_all_b_session_lid_ok_tropia_needs_closer_with_percentage():
    cons = consensus_items(shots("B"), 3)
    items = ed.complete_items(cons["items"], [("B", 16.9)] * 3, CFG, 20.0)
    by = {i["key"]: i for i in items}
    assert by["ptosis"]["level"] == "ok" and by["redness"]["level"] == "ok"
    t = by["tropia"]
    assert t["level"] == "unsure" and "16.9 من 20" in t["message"] and "15%" in t["message"]
    ov = overall_for(items)
    assert ov["level"] == "unsure" and "لا مؤشر ظاهر في" in ov["message"] and "قرّب الهاتف" in ov["message"]


def test_a_shots_are_not_blamed_on_resolution():
    cons = consensus_items(shots("A"), 3)
    items = ed.complete_items(cons["items"], [("A", 21.9)] * 3, CFG, 20.0)
    assert all("قرّب" not in (i.get("message") or "") for i in items)


def test_tropia_unsure_message_says_no_evidence_but_margin_too_wide():
    m = _message("tropia", {"decision": "inconclusive", "horizontal_pd": -3.1, "h_u_pd": 7.2, "reasons": []})
    assert "لا مؤشر على انحراف" in m and "لا يعني وجود حول" in m
    far = _message("tropia", {"decision": "inconclusive", "horizontal_pd": 6.5, "h_u_pd": 7.2, "reasons": []})
    assert "قريب من الحد" in far
