"""FR-06 / NFR-05 / ADR-46: يُرفض العيب التقني لا الإشارة المرضية (عين واحدة شبه مغلقة = تدلٍ شديد)."""
import numpy as np

from core.decision.ptosis_rules import decide_one_eye_closed
from core.quality import shot_quality as sq
from core.report.plain_text import photo_summary

IMG = np.full((900, 1600, 3), 120, np.uint8)


def eye(x, blink=False, glint=True):
    return {"found": True, "center": [x, 450.0], "radius_px": 150.0, "px_per_mm": 25.0, "cut": False, "luma": 120.0, "sharpness": 50.0,
            "measure_ok": not blink, "glint": glint and not blink, "blink": blink, "burnt": 0.0}


def run(monkeypatch, left, right, fn="check_shot"):
    seq = iter([left, right])
    monkeypatch.setattr(sq, "_eye", lambda *a, **k: next(seq))
    return sq.check_shot(IMG, object()) if fn == "check_shot" else sq.live_check(IMG, object(), 1600)


def test_one_eye_closed_with_the_other_open_is_not_rejected_and_not_a_glint_failure(monkeypatch):
    v = run(monkeypatch, eye(500.0, blink=True), eye(1100.0))
    assert v.accepted and "eyes_closed" not in v.reasons and "no_glint" not in v.reasons
    assert v.metrics["eye_closed"] == ["image_left_eye"]


def test_both_eyes_closed_is_a_blink_and_is_rejected(monkeypatch):
    v = run(monkeypatch, eye(500.0, blink=True), eye(1100.0, blink=True))
    assert not v.accepted and "eyes_closed" in v.reasons


def test_missing_glint_in_an_open_eye_is_still_rejected(monkeypatch):
    v = run(monkeypatch, eye(500.0), eye(1100.0, glint=False))
    assert not v.accepted and "no_glint" in v.reasons


def test_live_guidance_does_not_block_one_eye_closed(monkeypatch):
    r = run(monkeypatch, eye(500.0, blink=True), eye(1100.0), fn="live")
    assert r["checks"]["open"] is True and "eyes_closed" not in r["hints"]


def test_one_eye_nearly_closed_other_open_is_a_refer_decision_and_shown_as_refer():
    d = decide_one_eye_closed(0.1, 0.9, True, False)
    assert d["decision"] == "refer" and d["eye"] == "OD"
    assert decide_one_eye_closed(0.1, 0.1, True, True) is None                  # رمشة لا قرار
    assert decide_one_eye_closed(0.9, 0.9, False, False) is None
    assert decide_one_eye_closed(0.1, 0.3, True, False) is None                 # الأخرى ليست مفتوحة بوضوح: لا نحكم
    doc = {"one_eye_closed_decision": d, "eyes": {}}
    it = photo_summary(doc)["items"][0]
    assert it["key"] == "ptosis" and it["level"] == "refer" and "عين واحدة" in it["message"]
