import cv2
import numpy as np

from core.quality.frame_quality import assess_frame


def _textured(seed=0, size=400):
    rng = np.random.default_rng(seed)
    img = rng.integers(60, 190, (size, size), dtype=np.uint8)
    return cv2.GaussianBlur(img, (3, 3), 0)


def test_fr06_sharp_frame_passes():
    q = assess_frame(_textured())
    assert q.ok, q.reasons


def test_fr06_blurred_frame_rejected():
    blurred = cv2.GaussianBlur(_textured(), (0, 0), 8)
    q = assess_frame(blurred)
    assert not q.ok and "blur" in q.reasons


def test_fr06_clipped_frame_rejected():
    img = _textured()
    img[:, :60] = 255
    q = assess_frame(img)
    assert not q.ok and "overexposed_clipping" in q.reasons


def test_fr06_dark_frame_rejected():
    dark = (_textured() * 0.1).astype(np.uint8)
    q = assess_frame(dark)
    assert not q.ok and "too_dark" in q.reasons


def test_fr04_rejects_color_input():
    import pytest

    with pytest.raises(ValueError):
        assess_frame(np.zeros((10, 10, 3), np.uint8))
