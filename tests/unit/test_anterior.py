"""FR-12/FR-17 (امتداد، ADR-38): احمرار الملتحمة وتغطية الجفن العلوي للقزحية، قياساً وقراراً."""
import math
from pathlib import Path

import cv2
import numpy as np
import pytest

from core.decision.anterior_rules import decide_lid_height, decide_redness
from core.modules import anterior as an
from core.perception.postprocess import IRIS, LID, SCLERA
from core.report.plain_text import photo_summary


def fake_eye(w=400, h=300, rg=(1.0, 1.0)):
    """قطعة عين اصطناعية: صلبة (تُلوَّن)، قزحية دائرية، جفن في الأعلى."""
    patch = np.full((h, w, 3), 215, np.uint8)
    lab = np.full((h, w), SCLERA, np.uint8)
    cv2.circle(lab, (w // 2, h // 2), 60, IRIS, -1)
    lab[:25] = LID
    patch[..., 2] = np.clip(patch[..., 2] * rg[0], 0, 255)
    patch[..., 1] = np.clip(patch[..., 1] * rg[1], 0, 255)
    return patch, lab, [w // 2, h // 2, 60, 60, 0]


def test_sclera_pixels_exclude_glint_lashes_and_iris_halo():
    patch, lab, lim = fake_eye()
    patch[150:160, 30:40] = 255                                                   # لمعة محروقة
    patch[200:210, 300:310] = 20                                                  # ظل داكن
    m = an.sclera_pixels(patch, lab, lim)
    assert not m[155, 35] and not m[205, 305] and not m[150, 200] and m.sum() > 10000


def test_redness_index_rises_with_red_tint_and_is_robust_to_brightness():
    base = an.redness_index(*fake_eye()[:2], fake_eye()[2])
    dark = fake_eye()
    dark_patch = (dark[0] * 0.6).astype(np.uint8)
    dimmer = an.redness_index(dark_patch, dark[1], dark[2])
    red = fake_eye(rg=(1.0, 0.7))
    reddish = an.redness_index(*red[:2], red[2])
    assert abs(base["index"] - dimmer["index"]) < 0.3 and reddish["index"] > base["index"] + 5


def test_redness_index_not_ok_when_sclera_tiny():
    patch, lab, lim = fake_eye()
    lab[:] = LID
    assert an.redness_index(patch, lab, lim)["ok"] is False


def test_vertical_halfextent_of_rotated_ellipse():
    assert an.vertical_halfextent([0, 0, 100, 100, 37]) == pytest.approx(100)
    assert an.vertical_halfextent([0, 0, 200, 100, 0]) == pytest.approx(100)
    assert an.vertical_halfextent([0, 0, 200, 100, 90]) == pytest.approx(200)


def test_lid_coverage_sign_covering_vs_scleral_show():
    lim = [500, 500, 100, 100, 0]                                                # قمة الحوف y=400، 20 بكسل/ملم
    assert an.lid_coverage(lim, 430, 20)["cover_mm"] == pytest.approx(1.5)        # الجفن يغطي 1.5 ملم
    assert an.lid_coverage(lim, 380, 20)["cover_mm"] == pytest.approx(-1.0)       # بياض ظاهر فوق القزحية
    assert an.lid_coverage(None, 380, 20)["ok"] is False and an.lid_coverage(lim, None, 20)["ok"] is False


def ok(v):
    return {"ok": True, "index": v}


def test_redness_decision_normal_unsure_refer_and_asymmetry():
    assert decide_redness(ok(3.8), ok(4.0))["decision"] == "normal"
    assert decide_redness(ok(7.4), ok(7.2))["decision"] == "inconclusive"
    assert decide_redness(ok(10.0), ok(9.8))["decision"] == "refer"
    d = decide_redness(ok(8.0), ok(4.0))                                          # أحادي الجانب: فرق 4
    assert d["decision"] == "refer" and d["worse_eye"] == "OD"
    assert decide_redness(ok(6.5), ok(3.9))["decision"] == "inconclusive"         # فرق 2.6
    assert decide_redness(ok(4.0), None)["decision"] == "inconclusive"            # عين واحدة فقط ← لا «سليم»
    assert decide_redness(None, None)["decision"] == "inconclusive"


def cov(c, u=0.2):
    return {"ok": True, "cover_mm": c, "u_mm": u}


def test_lid_height_decision():
    assert decide_lid_height(cov(1.5), cov(1.2))["decision"] == "normal"
    d = decide_lid_height(cov(-1.0), cov(1.2))
    assert d["decision"] == "refer" and d["eyes"] == ["OD"]
    assert decide_lid_height(cov(0.1), cov(1.2))["decision"] == "inconclusive"    # عند الحوف ضمن عدم اليقين
    assert decide_lid_height(cov(1.5), None)["decision"] == "inconclusive"
    assert decide_lid_height(None, None)["decision"] == "inconclusive"


def test_summary_items_have_plain_messages_for_new_modules():
    doc = {"redness_decision": decide_redness(ok(10), ok(4)), "lidheight_decision": decide_lid_height(cov(-1.0), cov(1.2)), "eyes": {}}
    items = {i["key"]: i for i in photo_summary(doc)["items"]}
    assert items["redness"]["level"] == "refer" and "الطبيب" in items["redness"]["message"]
    assert items["lidheight"]["level"] == "refer" and "الغدة الدرقية" in items["lidheight"]["message"]


WEIGHTS = Path("dist/model_best_1.onnx")


