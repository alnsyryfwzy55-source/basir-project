import cv2
import numpy as np

from training.qc import image_issues, mask_issues


def _mask(iris_r=30, extra=False):
    m = np.zeros((128, 128), np.uint8)
    cv2.circle(m, (64, 64), 45, 1, -1)
    cv2.circle(m, (64, 64), iris_r, 2, -1)
    if extra:
        cv2.circle(m, (20, 20), 12, 2, -1)
    return m


def test_good_mask_has_no_issues_and_bad_masks_are_flagged():
    assert mask_issues(_mask()) == []
    assert mask_issues(np.zeros((128, 128), np.uint8)) == ["no_iris"]
    assert "iris_fragmented" in mask_issues(_mask(extra=True))
    assert "iris_too_small" in mask_issues(_mask(iris_r=5))
    full = np.full((128, 128), 2, np.uint8)
    assert "iris_too_large" in mask_issues(full)


def test_image_issues_flag_blur_and_dark_frames_only():
    rng = np.random.default_rng(0)
    sharp = rng.integers(40, 200, (128, 128), dtype=np.uint8)
    assert image_issues(sharp) == []
    assert "blur" in image_issues(cv2.GaussianBlur(sharp, (0, 0), 6))
    assert "too_dark" in image_issues((sharp // 12).astype(np.uint8))
