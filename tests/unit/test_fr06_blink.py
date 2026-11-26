import numpy as np
import pytest

from core.quality.blink import iris_visible_fraction, is_blink, load_min_visible_fraction
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, render_labels

M = EyeModel()
R = R_LIMBUS * M.px_per_mm


def _frac(cover_upper, cover_lower=0.0):
    return iris_visible_fraction(render_labels(M, 0, 0, lids=Lids(cover_upper=cover_upper, cover_lower=cover_lower)), R)


def test_fr06_visible_fraction_decreases_monotonically_as_lids_close():
    f = [_frac(c, c * 0.4) for c in (0.0, 0.15, 0.3, 0.5, 0.7, 0.9)]
    assert all(a > b for a, b in zip(f, f[1:]))
    assert f[0] == pytest.approx(1.06, abs=0.05)      # >1 قليلاً: مستوى القزحية أقرب للكاميرا من مستوى المعايرة (منظور)، فالتحيز نحو 6% عمداً ضمن هامش العتبة


def test_fr06_open_eyes_are_not_blinks_and_closed_eyes_are():
    for c in (0.0, 0.15, 0.25, 0.35):
        assert not is_blink(render_labels(M, 0, 0, lids=Lids(cover_upper=c)), R), c
    for c in (0.9, 0.97):
        assert is_blink(render_labels(M, 0, 0, lids=Lids(cover_upper=c, cover_lower=c * 0.4)), R), c


def test_fr06_no_iris_mask_counts_as_blink_and_bad_radius_is_an_error():
    assert is_blink(np.zeros((64, 64), np.uint8), R)
    with pytest.raises(ValueError):
        iris_visible_fraction(np.zeros((8, 8), np.uint8), 0)


def test_fr06_threshold_comes_from_config_and_is_overridable():
    assert load_min_visible_fraction() == 0.25
    lab = render_labels(M, 0, 0, lids=Lids(cover_upper=0.5))
    assert not is_blink(lab, R) and is_blink(lab, R, min_fraction=0.95)


def test_fr06_stray_islands_do_not_fake_an_open_eye():
    import cv2
    lab = render_labels(M, 0, 0, lids=Lids(cover_upper=0.97, cover_lower=0.4))
    for _ in range(5):
        cv2.circle(lab, (int(np.random.default_rng(1).integers(50, 600)), 40), 8, 2, -1)
    assert is_blink(lab, R)                  # أكبر مكوّن فقط يُحسب
