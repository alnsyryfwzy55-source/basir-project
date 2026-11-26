import cv2
import numpy as np
import pytest

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import fit_limbus_from_labels
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, geometry, render_labels

M = EyeModel()
R = R_LIMBUS * M.px_per_mm


def _errs(lids, n=12, seed=0, mutate=None):
    rng = np.random.default_rng(seed)
    mrng = np.random.default_rng(seed + 1000)       # مولّد مستقل للتشويه حتى لا يغيّر زوايا الدوران
    out, refused = [], 0
    for _ in range(n):
        yaw, pitch = rng.uniform(-10, 10, 2)
        lab = render_labels(M, yaw, pitch, lids=lids)
        if mutate:
            lab = mutate(lab, mrng)
        L = geometry(M, yaw, pitch)[0]
        try:
            lim = fit_limbus_from_labels(lab, expected_radius_px=R)
        except MeasureError:
            refused += 1
            continue
        out.append(np.hypot(lim.center[0] - L[0], lim.center[1] - L[1]))
    return out, refused


def test_clean_labels_are_measured_to_mask_precision():
    e, r = _errs(None)
    assert r == 0 and np.median(e) < 0.5 and max(e) < 0.8


@pytest.mark.parametrize("lids,bound", [(Lids(cover_upper=0.15), 1.0), (Lids(cover_upper=0.25), 1.3),
                                        (Lids(cover_upper=0.25, cover_lower=0.10), 1.5), (Lids(cover_upper=0.25, lashes=30), 1.4)])
def test_typical_lid_occlusion_is_measured_not_refused(lids, bound):
    """مع جفن عادي كانت الطريقة الكلاسيكية ترفض معظم الحالات أو تخطئ 5 بكسل؛ من القناع يبقى الخطأ ≤ بكسل ونصف (قناع مثالي)."""
    e, r = _errs(lids)
    assert r == 0 and max(e) < bound, (r, max(e))


def test_heavy_occlusion_is_refused_or_still_bounded():
    e, r = _errs(Lids(cover_upper=0.45))
    assert not e or max(e) < 3.5


def test_stray_iris_islands_do_not_change_the_result():
    def add_islands(lab, rng):
        lab = lab.copy()
        for _ in range(4):
            cv2.circle(lab, (int(rng.integers(20, 100)), int(rng.integers(20, 80))), 6, 2, -1)
        return lab
    clean, _ = _errs(Lids(cover_upper=0.15), seed=3)
    dirty, _ = _errs(Lids(cover_upper=0.15), seed=3, mutate=add_islands)
    assert len(clean) == len(dirty) and np.allclose(clean, dirty, atol=1e-9)


def test_boundary_jitter_of_one_pixel_keeps_error_small():
    def jitter(lab, rng):
        iris = (lab == 2).astype(np.float32)
        noisy = cv2.GaussianBlur(iris, (0, 0), 1.5) + rng.normal(0, 0.06, iris.shape)
        out = lab.copy(); out[(lab == 2)] = 1; out[noisy > 0.5] = 2; out[lab == 3] = 3
        return out
    e, r = _errs(Lids(cover_upper=0.15), mutate=jitter)
    assert r <= 2 and max(e) < 2.0


def test_refuses_without_visible_limbus_and_with_wrong_scale():
    lab = np.ones((480, 640), np.uint8); cv2.circle(lab, (320, 240), 100, 2, -1); lab[:] = np.where(lab == 1, 3, lab)   # كل الجوار جفن
    with pytest.raises(MeasureError):
        fit_limbus_from_labels(lab, expected_radius_px=100)
    ok = render_labels(M, 0, 0)
    fit_limbus_from_labels(ok, expected_radius_px=R)
    with pytest.raises(MeasureError):
        fit_limbus_from_labels(ok, expected_radius_px=R * 0.7)         # مقياس خاطئ بنسبة 30%
