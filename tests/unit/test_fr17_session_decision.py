from core.decision.session_decision import decide_session


def m(d, **k):
    return {"decision": d, "reasons": ["r"], **k}


def test_fr17_all_normal_gives_normal():
    r = decide_session({"tropia": m("normal"), "ptosis": m("normal"), "cover": m("normal"), "nystagmus": m("normal")})
    assert r["decision"] == "normal"


def test_fr17_any_refer_wins():
    r = decide_session({"tropia": m("normal"), "ptosis": m("refer"), "cover": m("normal")})
    assert r["decision"] == "refer" and r["referring_modules"] == ["ptosis"]


def test_fr17_skipped_cover_blocks_normal():          # NFR-05: لا «سليم» بلا فحص تغطية
    r = decide_session({"tropia": m("normal"), "ptosis": m("normal"), "cover": {"skipped": "no step"}})
    assert r["decision"] == "inconclusive"


def test_fr17_inconclusive_required_blocks_normal():
    assert decide_session({"tropia": m("inconclusive"), "ptosis": m("normal"), "cover": m("normal")})["decision"] == "inconclusive"


def test_fr17_refer_noted_with_weak_modules():
    r = decide_session({"tropia": m("refer"), "ptosis": m("inconclusive"), "cover": m("normal")})
    assert r["decision"] == "refer" and any("not yet conclusive" in x for x in r["reasons"])


def test_fr17_informational_never_normalises():
    r = decide_session({"tropia": m("normal"), "ptosis": m("normal"), "cover": m("normal"), "npc": {"break_found": False}, "nystagmus": m("inconclusive")})
    assert r["decision"] == "inconclusive"
