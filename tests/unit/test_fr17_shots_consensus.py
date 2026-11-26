"""FR-17: إجماع الصور يفضّل «غير حاسم» (قاعدة 16، NFR-05)."""
from core.decision.shots_consensus import consensus_items


def shot(i, lv, sharp=50, key="ptosis", capped=False):
    return {"shot_id": f"s{i}", "sharpness": sharp, "items": [{"key": key, "title": "الجفون", "level": lv, "value": f"{i}", "message": "m", "details": {"reasons": []}, "capped": capped}]}


def lv(res, key="ptosis"):
    return next(i["level"] for i in res["items"] if i["key"] == key)


def test_too_few_valid_shots_is_unsure_never_ok():
    r = consensus_items([shot(1, "ok"), shot(2, "ok")], min_valid=3)
    assert r["overall"]["level"] == "unsure" and r["items"] == []


def test_all_ok_is_ok():
    assert lv(consensus_items([shot(i, "ok") for i in range(4)], 3)) == "ok"


def test_single_refer_among_ok_is_unsure_not_ok():
    assert lv(consensus_items([shot(1, "refer"), shot(2, "ok"), shot(3, "ok"), shot(4, "ok")], 3)) == "unsure"


def test_majority_refer_is_refer():
    assert lv(consensus_items([shot(1, "refer"), shot(2, "refer"), shot(3, "ok"), shot(4, "ok")], 3)) == "refer"


def test_capped_tropia_never_becomes_ok():
    r = consensus_items([shot(i, "unsure", key="tropia", capped=True) for i in range(4)], 3)
    assert lv(r, "tropia") == "unsure"


def test_representative_is_sharpest_matching_shot():
    r = consensus_items([shot(1, "ok", 10), shot(2, "ok", 90), shot(3, "ok", 40)], 3)
    assert r["representative"] == "s2"


def test_unanimous_unsure_keeps_core_reason_not_disagreement_message():
    r = consensus_items([shot(i, "unsure") for i in range(4)], 3)
    it = r["items"][0]
    assert it["level"] == "unsure" and it["message"] == "m" and "تباينت" not in it["message"]
