"""مستوى الدليل واتساق القياس بين صور الجلسة (ADR-44)."""
import copy

from core.report.evidence import annotate, consistency, load_cfg

CFG = load_cfg()


def _s(od, os_=None, key="mrd1"):
    return [{key: {"OD": a, "OS": (os_[i] if os_ else a)}} for i, a in enumerate(od)]


def test_fr18_consistency_levels_follow_the_between_shot_sd():
    sp = CFG["consistency"]["ptosis"]
    assert consistency(_s([5.0, 5.1, 5.0, 5.05]), sp, 3)["level"] == "high"
    assert consistency(_s([5.0, 5.7, 4.5, 5.3]), sp, 3)["level"] == "medium"
    assert consistency(_s([5.0, 6.5, 3.9, 5.6]), sp, 3)["level"] == "low"


def test_fr18_the_worse_eye_decides_and_too_few_shots_give_na():
    sp = CFG["consistency"]["ptosis"]
    r = consistency(_s([5.0, 5.0, 5.0], [4.0, 5.9, 3.8]), sp, 3)         # عين ثابتة وأخرى متقلبة: لا نخفي المتقلبة
    assert r["level"] == "low"
    assert consistency(_s([5.0, 5.1]), sp, 3)["level"] == "na"
    assert consistency([{"mrd1": None}, {}], sp, 3)["level"] == "na"      # قيم غائبة لا تنهار ولا تدّعي


def test_fr18_annotate_labels_items_without_touching_decision_or_value():
    items = [{"key": "ptosis", "level": "ok", "value": "x"}, {"key": "tropia", "level": "unsure", "value": "y"}, {"key": "unknown", "level": "ok", "value": "z"}]
    before = copy.deepcopy(items)
    out = annotate(items, [{"mrd1": {"OD": 5.0, "OS": 5.0}, "h_pd": 1.0}] * 3, CFG)
    assert [(i["level"], i["value"]) for i in out] == [(i["level"], i["value"]) for i in before]
    assert out[0]["evidence"]["label_ar"] == "قياس تقديري" and out[1]["evidence"]["label_ar"] == "مؤشر أولي" and "evidence" not in out[2]


def test_fr18_evidence_config_is_consistent_and_never_overclaims():
    for k, m in CFG["modules"].items():
        assert m["level"] in CFG["levels"] and m["basis"] and m["source"] and m["next"], k
    for k, c in CFG["consistency"].items():
        if isinstance(c, dict):
            assert 0 < c["high_sd"] < c["medium_sd"], k
    assert CFG["modules"]["tropia"]["level"] == "indicative" and CFG["modules"]["lidheight"]["level"] == "indicative"   # معايرة اصطناعية فقط
    assert all(m["level"] != "screening" for k, m in CFG["modules"].items() if k in ("ptosis", "tropia", "redness"))     # لا نرفع بند بلا بيانات سريرية
