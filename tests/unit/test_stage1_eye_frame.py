import cv2
import numpy as np

from core.modules.eye_frame import measure_eye
from synthetic.eye_model import EyeModel, Lids, geometry, render, render_labels

M = EyeModel()


def _frame(yaw, pitch, lids=None, seed=0):
    rng = np.random.default_rng(seed)
    img, _ = render(M, yaw, pitch, lids=lids, noise_sigma=2.0, blur_sigma=0.8, rng=rng)
    return img, render_labels(M, yaw, pitch, lids=lids)


def test_pipeline_measures_the_corneal_vector_on_open_eyes_with_lids():
    for lids in (None, Lids(cover_upper=0.2, cover_lower=0.08, lashes=20)):
        errs = []
        for i, (yaw, pitch) in enumerate([(-8, 2), (0, 0), (5, -4), (9, 6)]):
            img, lab = _frame(yaw, pitch, lids, seed=i)
            r = measure_eye(img, lab, M.px_per_mm)
            assert r.ok, r.reason
            L, P = geometry(M, yaw, pitch)[:2]
            true_v = np.array(P) - np.array(L)
            errs.append(np.hypot(*(np.array(r.vector_px) - true_v)))
            assert len(r.limbus) == 5 and r.vector_mm[0] == r.vector_px[0] / M.px_per_mm
        assert max(errs) < 0.6, errs                       # بكسل؛ أي 0.03 ملم عند 20 بكسل/ملم (اصطناعي، قناع مثالي)


def test_pipeline_refuses_with_a_written_reason_instead_of_guessing():
    img, lab = _frame(0, 0, Lids(cover_upper=0.97, cover_lower=0.4))
    r = measure_eye(img, lab, M.px_per_mm)
    assert not r.ok and r.reason == "blink" and r.limbus is None and r.vector_px is None
    img, lab = _frame(0, 0)
    flat = np.full_like(img, 128)
    r = measure_eye(flat, lab, M.px_per_mm)
    assert not r.ok and r.reason.startswith(("refine", "glint"))
    no_glint, _ = render(M, 0, 0, noise_sigma=0.0); no_glint = np.minimum(no_glint, 199).astype(np.uint8)
    assert not measure_eye(no_glint, lab, M.px_per_mm).ok


def test_pipeline_input_validation_and_determinism():
    img, lab = _frame(3, 3)
    a, b = measure_eye(img, lab, M.px_per_mm), measure_eye(img, lab, M.px_per_mm)
    assert a == b
    import pytest
    with pytest.raises(ValueError):
        measure_eye(img[:10], lab, M.px_per_mm)
    with pytest.raises(ValueError):
        measure_eye(img, lab, 0)


def test_fr09_bright_reflection_on_the_lid_is_not_taken_as_the_corneal_glint():
    lids = Lids(cover_upper=0.2, cover_lower=0.08)
    img, _ = _frame(0, 0, lids)
    lab = render_labels(M, 0, 0, lids=lids)
    ok = measure_eye(img, lab, M.px_per_mm)
    assert ok.ok
    fake = img.copy()
    lid_y = int(np.argmax(np.isin(lab[:, 320], (1, 2)))) - 6                 # فوق حافة الجفن العلوي
    fake[lid_y - 2:lid_y + 3, 316:325] = 255
    cv2.circle(fake, (int(ok.glint[0]), int(ok.glint[1])), 6, 130, -1)       # أخفِ اللمعة الحقيقية
    r = measure_eye(fake, lab, M.px_per_mm)
    assert not r.ok and r.reason.startswith("glint")


def test_fr09_fixed_axes_refinement_keeps_accuracy_and_reports_the_center_spread():
    errs = []
    for i, (yaw, pitch) in enumerate([(0, 0), (6, -3), (-8, 4), (3, 3)]):
        lids = Lids(cover_upper=0.35, cover_lower=0.08, lashes=15)               # الجفن يغطي القزحية: أقواس جانبية قصيرة
        img, lab = _frame(yaw, pitch, lids, seed=i)
        r = measure_eye(img, lab, M.px_per_mm)
        assert r.ok, r.reason
        L, P = geometry(M, yaw, pitch)[:2]
        errs.append(np.hypot(*(np.array(r.vector_px) - (np.array(P) - np.array(L)))))
        assert r.limbus_spread_px is not None and len(r.limbus_spread_px) == 2 and "refine_stability_mm" in r.quality
    assert max(errs) < 1.4, errs


def test_fr09_a_clear_eye_with_short_lateral_arcs_is_measured_with_wider_uncertainty_not_rejected():
    import pytest
    from core.geometry.limbus_refine import refine_limbus
    from core.geometry.limbus_mask import fit_limbus_from_labels
    img, lab = _frame(0, 0, Lids(cover_upper=0.40, cover_lower=0.15, lashes=10))
    l0 = fit_limbus_from_labels(lab, expected_radius_px=118.0)
    lim = refine_limbus(img, lab, l0, search=3.0, fixed_axes=True)
    assert lim.axes == pytest.approx((l0.axes[0] * (lim.axes[0] / l0.axes[0]), l0.axes[1] * (lim.axes[0] / l0.axes[0])))   # المحاوران بنسبتهما نفسها (مقياس فقط)
    assert 0.95 <= lim.axes[0] / l0.axes[0] <= 1.05
    assert abs(lim.center[0] - l0.center[0]) < 3 and abs(lim.center[1] - l0.center[1]) < 3
    r = measure_eye(img, lab, M.px_per_mm)
    assert r.ok and r.limbus_spread_px is not None


def test_stage3_vertical_uncertainty_widens_with_the_limbus_center_spread():
    from core.geometry.hirschberg import load_calibration
    from core.modules.tropia import measure_deviation
    cal = load_calibration()
    a = measure_deviation((0.1, 0.1), (-0.1, 0.1), cal["OD"], cal["OS"], 40.0, 3.0)
    b = measure_deviation((0.1, 0.1), (-0.1, 0.1), cal["OD"], cal["OS"], 40.0, 3.0, 9.0)
    assert b.v_u_pd > 2.5 * a.v_u_pd and abs(b.h_u_pd - a.h_u_pd) < 1e-9 and b.vertical_pd == a.vertical_pd


def test_fr09_a_brighter_tear_reflection_far_from_the_center_does_not_hide_the_corneal_glint():
    img, lab = _frame(0, 0, Lids(cover_upper=0.2, cover_lower=0.08))
    ok = measure_eye(img, lab, M.px_per_mm)
    assert ok.ok
    fake = img.copy()
    cy = int(ok.limbus[1] + 0.68 * ok.limbus[2]); cx = int(ok.limbus[0] + 10)       # انعكاس دمع ألمع على 0.68 من نصف القطر
    fake[cy - 3:cy + 4, cx - 3:cx + 4] = 255
    fake[int(ok.glint[1]) - 1:int(ok.glint[1]) + 2, int(ok.glint[0]) - 1:int(ok.glint[0]) + 2] = 235          # لمعة القرنية أخفت قليلاً
    r = measure_eye(fake, lab, M.px_per_mm)
    assert r.ok and np.hypot(r.glint[0] - ok.glint[0], r.glint[1] - ok.glint[1]) < 1.5, r.reason
