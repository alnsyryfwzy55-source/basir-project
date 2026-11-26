import cv2
import numpy as np
import pytest

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.geometry.limbus_refine import refine_limbus
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, geometry, render, render_labels

M = EyeModel()
R = R_LIMBUS * M.px_per_mm


def _jitter(lab, rng):
    iris = (lab == 2).astype(np.float32)
    noisy = cv2.GaussianBlur(iris, (0, 0), 1.5) + rng.normal(0, 0.06, iris.shape)
    out = lab.copy(); out[lab == 2] = 1; out[noisy > 0.5] = 2; out[lab == 3] = 3
    return out


def _run(lids, n=12, seed=1):
    rng = np.random.default_rng(seed)
    e0, e1 = [], []
    for _ in range(n):
        yaw, pitch = rng.uniform(-10, 10, 2)
        img, _ = render(M, yaw, pitch, lids=lids, noise_sigma=2.0, blur_sigma=0.8, rng=rng)
        lab = _jitter(render_labels(M, yaw, pitch, lids=lids), rng)
        L = geometry(M, yaw, pitch)[0]
        lim0 = fit_limbus_from_labels(lab, expected_radius_px=R)
        lim1 = refine_limbus(img, lab, lim0)
        e0.append(np.hypot(lim0.center[0] - L[0], lim0.center[1] - L[1]))
        e1.append(np.hypot(lim1.center[0] - L[0], lim1.center[1] - L[1]))
    return np.array(e0), np.array(e1)


@pytest.mark.parametrize("lids", [None, Lids(cover_upper=0.15), Lids(cover_upper=0.25, cover_lower=0.10)])
def test_refinement_on_the_original_image_beats_the_mask_and_reaches_subpixel(lids):
    e0, e1 = _run(lids)
    assert np.median(e1) < 0.35 and np.percentile(e1, 95) < 0.6
    assert np.median(e1) <= np.median(e0) + 1e-9


def test_refinement_improves_the_tail_with_lids():
    e0, e1 = _run(Lids(cover_upper=0.25), n=16)
    assert np.percentile(e1, 95) < np.percentile(e0, 95)


def test_low_contrast_image_is_refused_not_guessed():
    rng = np.random.default_rng(2)
    lab = render_labels(M, 0, 0)
    flat = np.full(lab.shape, 128, np.uint8)
    lim0 = fit_limbus_from_labels(lab, expected_radius_px=R)
    with pytest.raises(MeasureError):
        refine_limbus(flat, lab, lim0)
    noise = rng.integers(100, 112, lab.shape).astype(np.uint8)          # ضجيج بتباين أقل من العتبة
    with pytest.raises(MeasureError):
        refine_limbus(noise, lab, lim0)


def test_refinement_is_deterministic():
    img, _ = render(M, 5, -3, noise_sigma=2.0, blur_sigma=0.8, rng=np.random.default_rng(0))
    lab = render_labels(M, 5, -3)
    lim0 = fit_limbus_from_labels(lab, expected_radius_px=R)
    assert refine_limbus(img, lab, lim0) == refine_limbus(img, lab, lim0)
