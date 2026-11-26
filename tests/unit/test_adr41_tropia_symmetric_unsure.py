"""ADR-41: انحراف متماثل بين العينين (قد يكون تقارباً من مسافة قريبة) يُعرض «غير حاسم» لا «إحالة»؛ والإحالة الأحادية تبقى إحالة."""
from core.report.plain_text import build_items, overall_for


def _tropia(reasons):
    return {"decision": "refer", "value": 23.7, "direction": "exo", "reasons": reasons, "versions": {}}


def test_fr17_symmetric_pattern_is_unsure_not_refer():
    it = build_items({"tropia": _tropia(["horizontal exo deviation 23.7 PD >= 8 PD", "symmetric pattern between the eyes: may reflect fixation farther or nearer than the lens; retake looking straight at the lens"])})[0]
    assert it["level"] == "unsure" and it["value"] is None
    assert overall_for([it])["level"] == "unsure"                       # لا «يُنصح بمراجعة طبيب» من هذا النمط وحده


def test_fr17_unilateral_deviation_still_refers():
    it = build_items({"tropia": _tropia(["horizontal exo deviation 14.0 PD >= 8 PD"])})[0]
    assert it["level"] == "refer"
