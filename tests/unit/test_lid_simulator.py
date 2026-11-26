import numpy as np
import pytest

from synthetic.eye_model import EyeModel, Lids, render_labels
from training.lid_simulator import _upper_margin, lower_upper_lid

M = EyeModel()


def _scene(cover_upper=0.1):
    lab = render_labels(M, 0, 0, lids=Lids(cover_upper=cover_upper, cover_lower=0.08))
    rng = np.random.default_rng(0)
    img = np.stack([np.where(lab == 3, 150, np.where(lab == 2, 60, 210))] * 3, -1).astype(np.uint8)
    return img + rng.integers(0, 3, img.shape).astype(np.uint8), lab


def test_margin_moves_down_by_the_requested_fraction_at_the_iris_center():
    img, lab = _scene()
    D = float((lab == 2).any(0).sum())
    for c in (0.1, 0.25, 0.4):
        s = lower_upper_lid(img, lab, c)
        cx = int(np.median(np.where(lab == 2)[1]))
        got = _upper_margin(s.labels)[cx] - _upper_margin(lab)[cx]
        assert abs(got - c * s.iris_width_px) < 1.5, (c, got)
        assert abs(s.margin_y[cx] - _upper_margin(s.labels)[cx]) < 1.5          # الحقيقة المرجعية تطابق القناع الجديد
    assert D > 100


def test_content_below_the_new_margin_is_unchanged_and_labels_match_the_image():
    img, lab = _scene()
    s = lower_upper_lid(img, lab, 0.3)
    cx = int(np.median(np.where(lab == 2)[1]))
    y_new = int(np.ceil(s.margin_y[cx])) + 3
    assert np.array_equal(s.image[y_new:y_new + 40, cx], img[y_new:y_new + 40, cx])
    assert np.array_equal(s.labels[y_new:y_new + 40, cx], lab[y_new:y_new + 40, cx])
    assert (s.labels == 2).sum() < (lab == 2).sum()                                # القزحية المرئية تقل


def test_zero_cover_is_identity_and_inputs_are_validated():
    img, lab = _scene()
    s = lower_upper_lid(img, lab, 0.0)
    assert np.array_equal(s.labels, lab) and np.abs(s.image.astype(int) - img.astype(int)).max() <= 1
    with pytest.raises(ValueError):
        lower_upper_lid(img, lab, 0.9)
    with pytest.raises(ValueError):
        lower_upper_lid(img[:10], lab, 0.2)
    with pytest.raises(ValueError):
        lower_upper_lid(img, np.ones_like(lab), 0.2)
