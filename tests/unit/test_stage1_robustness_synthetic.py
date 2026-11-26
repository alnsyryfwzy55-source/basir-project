import numpy as np
import pytest

from bench.robustness_synthetic import cell
from core.geometry.eye_target import MeasureError, fit_limbus_constrained, locate_iris
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, render


def test_clean_eye_is_measured_accurately_with_no_refusal():
    r = cell(EyeModel(), None, 10)
    assert r["refused"] == 0 and r["limbus_err_px"]["p95"] < 0.5 and r["vector_err_pd"]["max"] < 0.6


@pytest.mark.parametrize("lids", [Lids(cover_upper=0.25, cover_lower=0.10),
                                  Lids(cover_upper=0.20, cover_lower=0.08, lashes=30),
                                  Lids(cover_upper=0.35)])
def test_occluded_eye_is_refused_or_accurate_never_silently_wrong(lids):
    """الحالة الخطيرة: خطأ كبير بلا رفض (كانت 32 بكسل قبل القيد الفيزيائي على حجم الحوف)."""
    r = cell(EyeModel(pupil_magnification=1.13), lids, 10)
    if r["limbus_err_px"]["max"] is not None:
        assert r["limbus_err_px"]["max"] < 1.0, r


def test_constrained_fit_rejects_wrong_expected_size():
    # القيد الفيزيائي: إن لم يكن حجم الحوف المتوقع (من المعايرة) مطابقاً بنحو ±12% فلا قياس
    rng = np.random.default_rng(1)
    m = EyeModel()
    img, _ = render(m, 0, 0, noise_sigma=2, rng=rng)
    c, _ = locate_iris(img)
    fit_limbus_constrained(img, c, R_LIMBUS * m.px_per_mm)             # صحيح: ينجح
    with pytest.raises(MeasureError):
        fit_limbus_constrained(img, c, R_LIMBUS * m.px_per_mm * 0.7)   # مقياس خاطئ بنسبة 30%: يُرفض


def test_robustness_cell_is_deterministic():
    a = cell(EyeModel(), Lids(cover_upper=0.15), 6, seed=3)
    assert a == cell(EyeModel(), Lids(cover_upper=0.15), 6, seed=3)
