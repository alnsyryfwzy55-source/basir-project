"""FR-06/ADR-52: قزحية مائلة عند زاوية العين (حول واضح) تُقبل وتُحال، ولا تُرفض كـ«عين واحدة فقط»؛ العين المغمضة أو الغائبة تبقى عيباً تقنياً."""
import numpy as np

from core.decision import gaze_deviation as gd
from core.perception.postprocess import IRIS, SCLERA
from core.report.plain_text import photo_summary


def labels(iris_cx, scl_x0, scl_x1, iris_r=10, size=(60, 120)):
    lab = np.zeros(size, np.uint8)
    lab[20:40, scl_x0:scl_x1] = SCLERA
    yy, xx = np.ogrid[:size[0], :size[1]]
    lab[(xx - iris_cx) ** 2 + (yy - 30) ** 2 <= iris_r ** 2] = IRIS
    return lab


REF = np.pi * 10 ** 2


def test_iris_pushed_to_the_corner_is_detected():
    st = gd.iris_edge_stats(labels(iris_cx=20, scl_x0=8, scl_x1=100))     # القزحية ملتصقة بزاوية اليسار: البياض كله على يمينها
    assert st["side"] > 0.9 and gd.at_canthus(st, REF)


def test_centered_iris_is_not_flagged():
    st = gd.iris_edge_stats(labels(iris_cx=60, scl_x0=20, scl_x1=100))
    assert st["side"] < 0.7 and not gd.at_canthus(st, REF)


def test_tiny_or_missing_iris_is_a_technical_defect_not_a_sign():
    assert not gd.at_canthus(gd.iris_edge_stats(labels(iris_cx=20, scl_x0=8, scl_x1=100, iris_r=3)), REF)   # قزحية صغيرة جداً: عين مغمضة/غائبة
    assert not gd.at_canthus(gd.iris_edge_stats(np.zeros((60, 120), np.uint8)), REF)


def test_decision_is_refer_with_written_reason_and_plain_message():
    st = gd.iris_edge_stats(labels(iris_cx=20, scl_x0=8, scl_x1=100))
    d = gd.decide("OS", st)
    assert d["decision"] == "refer" and d["hidden_iris_eye"] == "OS" and "severe gaze deviation" in d["reasons"][0] and d["value"] is None
    items = photo_summary({"tropia_experimental": d, "eyes": {}})["items"]
    t = next(i for i in items if i["key"] == "tropia")
    assert t["level"] == "refer" and "تميل بشدة" in t["message"]
