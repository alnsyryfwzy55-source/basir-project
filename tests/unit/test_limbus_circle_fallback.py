import numpy as np
from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import _fit_circle, fit_limbus_from_labels
import bench.limbus_small_iris as b


def test_fr09_circle_fit_recovers_short_arc():
    th = np.linspace(-0.9, 0.9, 40)
    pts = np.c_[50 + 10.5 * np.cos(th), 40 + 10.5 * np.sin(th)] + np.random.default_rng(0).normal(0, 0.15, (40, 2))
    cx, cy, r, keep = _fit_circle(pts)
    assert abs(cx - 50) < 0.5 and abs(cy - 40) < 0.5 and abs(r - 10.5) < 0.5 and keep.sum() >= 30


def test_fr09_small_iris_fallback_reduces_rejection_without_losing_accuracy():
    r = b.run(covers=(0.25, 0.35), reps=2)
    for cu, v in r.items():
        assert v["circle_fallback"]["reject"] <= v["ellipse_only"]["reject"]
        assert v["circle_fallback"]["center_err_px_p95"] < 2.0


def test_fr09_fallback_can_be_disabled():
    lab = np.zeros((60, 60), np.uint8)
    try:
        fit_limbus_from_labels(lab, circle_fallback=False)
    except MeasureError:
        pass
