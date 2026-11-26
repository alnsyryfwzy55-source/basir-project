import cv2
import numpy as np
import pytest

from training.data_tools import assert_no_leakage, find_duplicates, group_split, phash
from training.metrics import boundary_distance_px, dice


def _img(seed=0):
    rng = np.random.default_rng(seed)
    return cv2.GaussianBlur(rng.integers(0, 255, (128, 128), dtype=np.uint8), (0, 0), 3)


def test_phash_matches_recompressed_and_resized_copy_but_not_other_image():
    a = _img(1)
    ok, buf = cv2.imencode(".jpg", a, [cv2.IMWRITE_JPEG_QUALITY, 60])
    b = cv2.resize(cv2.imdecode(buf, 0), (96, 96))
    h = {"a": phash(a), "b": phash(b), "c": phash(_img(2))}
    pairs = {(x, y) for x, y, _ in find_duplicates(h, 6)}
    assert ("a", "b") in pairs and ("a", "c") not in pairs


def test_group_split_is_deterministic_person_level_and_roughly_70_15_15():
    group_of = {f"img{i}_{k}": f"person{i}" for i in range(400) for k in range(3)}
    s1, s2 = group_split(group_of), group_split(dict(reversed(list(group_of.items()))))
    assert s1 == s2
    assert_no_leakage(group_of, s1)
    n = sum(len(s1[k]) for k in ("train", "val", "test"))
    assert 0.62 < len(s1["train"]) / n < 0.78 and 0.08 < len(s1["test"]) / n < 0.22


def test_group_split_refuses_too_few_groups_and_detects_leakage():
    with pytest.raises(ValueError):
        group_split({f"f{i}": f"g{i % 3}" for i in range(30)})
    g = {"a": "p1", "b": "p1"}
    with pytest.raises(AssertionError):
        assert_no_leakage(g, {"train": ["a"], "val": ["b"], "test": []})


def test_dice_and_boundary_distance_on_known_shifts():
    gt = np.zeros((100, 100), np.uint8); cv2.circle(gt, (50, 50), 30, 1, -1)
    assert dice(gt, gt) == 1.0 and boundary_distance_px(gt, gt) == 0.0
    sh = np.zeros_like(gt); cv2.circle(sh, (53, 50), 30, 1, -1)
    d = boundary_distance_px(sh, gt)
    assert 1.0 < d < 3.5                                   # إزاحة 3 بكسل ← متوسط مسافة سطحية بين 1 و3.5
    assert np.isnan(boundary_distance_px(np.zeros_like(gt), gt))
