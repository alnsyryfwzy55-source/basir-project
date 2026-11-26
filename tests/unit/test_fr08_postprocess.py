import cv2
import numpy as np

from core.perception.postprocess import IRIS, LID, SCLERA, clean_label_map, drop_small, keep_largest, n_iris_components
from training.metrics import boundary_distance_px


def _pred():
    p = np.zeros((128, 128), np.uint8)
    cv2.circle(p, (64, 64), 25, IRIS, -1)
    cv2.circle(p, (15, 15), 4, IRIS, -1)         # جزيرة قزحية بعيدة
    cv2.circle(p, (110, 100), 3, IRIS, -1)
    cv2.rectangle(p, (5, 60), (30, 70), SCLERA, -1); cv2.rectangle(p, (100, 60), (125, 70), SCLERA, -1)   # صلبة بجانبين طبيعيين
    cv2.circle(p, (60, 5), 1, SCLERA, -1)        # فتات صلبة
    return p


def test_iris_keeps_only_the_largest_component_and_error_collapses():
    p = _pred(); gt = (np.zeros_like(p) + 0).astype(np.uint8); cv2.circle(gt, (64, 64), 25, IRIS, -1)
    assert n_iris_components(p) == 3
    raw = boundary_distance_px(p == IRIS, gt == IRIS)
    c = clean_label_map(p)
    assert n_iris_components(c) == 1
    assert boundary_distance_px(c == IRIS, gt == IRIS) < 0.2 < raw / 5


def test_sclera_two_natural_sides_are_kept_but_specks_removed():
    c = clean_label_map(_pred())
    from core.perception.postprocess import components
    assert len(components(c == SCLERA)[1]) == 2
    assert c[5, 60] == 0


def test_clean_is_idempotent_and_leaves_other_labels_untouched():
    p = _pred(); p[:20, 100:] = LID
    c = clean_label_map(p)
    assert np.array_equal(c, clean_label_map(c)) and (c == LID).sum() == (p == LID).sum()
    assert keep_largest(np.zeros((8, 8), np.uint8)).sum() == 0 and drop_small(np.zeros((8, 8), np.uint8)).sum() == 0
