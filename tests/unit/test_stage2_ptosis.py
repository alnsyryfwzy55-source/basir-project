import numpy as np
import pytest

from core.modules.eye_frame import measure_eye
from core.modules.ptosis import measure_lids
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, geometry, render, render_labels

M = EyeModel()
R_PX = R_LIMBUS * M.px_per_mm


def _truth(lids: Lids, x: float, y: float):
    cx0, cy0 = M.center_px
    curve = lids.curvature * (x - cx0) ** 2 / (2.0 * R_PX)
    up = cy0 - R_PX + lids.cover_upper * 2 * R_PX + curve
    lo = cy0 + R_PX - lids.cover_lower * 2 * R_PX - curve
    return (y - up) / M.px_per_mm, (lo - y) / M.px_per_mm


def test_fr12_mrd_matches_synthetic_truth_within_pixel_resolution():
    errs = []
    for cu in (0.10, 0.2, 0.3, 0.4):
        for yaw, pitch in ((0, 0), (6, -3), (-8, 4)):
            lids = Lids(cover_upper=cu, cover_lower=0.08)
            lab = render_labels(M, yaw, pitch, lids=lids)
            _, P = geometry(M, yaw, pitch)[:2]
            r = measure_lids(lab, P, M.px_per_mm)
            assert r.ok, (cu, r.reason)
            t1, t2 = _truth(lids, *P)
            errs += [abs(r.mrd1_mm - t1), abs(r.mrd2_mm - t2), abs(r.fissure_mm - (t1 + t2))]
    assert max(errs) < 0.06, max(errs)         # ملم؛ بكسل واحد = 0.05 ملم عند 20 بكسل/ملم


def test_fr12_ptosis_is_distinguished_from_normal():
    n = measure_lids(render_labels(M, 0, 0, lids=Lids(cover_upper=0.2, cover_lower=0.08)), geometry(M, 0, 0)[1], M.px_per_mm)
    p = measure_lids(render_labels(M, 0, 0, lids=Lids(cover_upper=0.4, cover_lower=0.08)), geometry(M, 0, 0)[1], M.px_per_mm)
    assert n.ok and p.ok and p.mrd1_mm < n.mrd1_mm - 1.0


def test_fr12_refuses_instead_of_guessing():
    lab = render_labels(M, 0, 0, lids=Lids(cover_upper=0.2, cover_lower=0.08))
    P = geometry(M, 0, 0)[1]
    assert not measure_lids(lab, (5, 5), M.px_per_mm).ok                 # لمعة خارج فتحة العين
    assert not measure_lids(lab, (-3, 10), M.px_per_mm).ok               # خارج الإطار
    full = np.ones_like(lab)                                             # لا جفون: الحافة تلمس إطار الصورة
    r = measure_lids(full, P, M.px_per_mm)
    assert not r.ok and r.reason == "margin_touches_frame_edge"
    with pytest.raises(ValueError):
        measure_lids(lab, P, 0)


def test_fr12_chain_from_frame_measurement():
    lids = Lids(cover_upper=0.25, cover_lower=0.08, lashes=15)
    rng = np.random.default_rng(1)
    img, _ = render(M, 3, 2, lids=lids, noise_sigma=2.0, blur_sigma=0.8, rng=rng)
    lab = render_labels(M, 3, 2, lids=lids)
    eye = measure_eye(img, lab, M.px_per_mm)
    assert eye.ok
    r = measure_lids(lab, eye.glint, M.px_per_mm)
    t1, _ = _truth(lids, *geometry(M, 3, 2)[1])
    assert r.ok and abs(r.mrd1_mm - t1) < 0.12


def _hide_glint(img, eye, skin=170):
    out = img.copy()
    x, y = int(eye.glint[0]), int(eye.glint[1])
    out[y - 9:y + 10, x - 9:x + 10] = skin
    return out


def test_fr12_severe_ptosis_with_hidden_glint_is_estimated_from_limbus_center():
    from core.modules.ptosis import measure_lids_from_limbus
    errs = []
    for cu in (0.30, 0.40, 0.50):
        for yaw, pitch in ((0, 0), (6, -3), (-8, 4)):
            lids = Lids(cover_upper=cu, cover_lower=0.08)
            lab = render_labels(M, yaw, pitch, lids=lids)
            L, _ = geometry(M, yaw, pitch)[:2]
            lim = [*L, 118.0, 118.0, 0.0]
            r = measure_lids_from_limbus(lab, lim, M.px_per_mm)
            assert r.ok and r.proxy, (cu, r.reason)
            cx0, cy0 = M.center_px
            up = cy0 - R_PX + cu * 2 * R_PX + lids.curvature * (L[0] - cx0) ** 2 / (2.0 * R_PX)
            errs.append(abs(r.mrd1_mm - (L[1] - up) / M.px_per_mm))
    assert max(errs) < 0.08, max(errs)


def test_fr12_severe_ptosis_when_normal_chain_refuses_is_still_detected():
    from core.decision.ptosis_rules import decide_ptosis
    from core.modules.ptosis import measure_lids_relaxed
    errs = []
    for yaw, pitch in ((0, 0), (6, -3), (-8, 4)):
        lids = Lids(cover_upper=0.5, cover_lower=0.08)
        img, _ = render(M, yaw, pitch, lids=lids, noise_sigma=2.0, blur_sigma=0.8, rng=np.random.default_rng(3))
        lab = render_labels(M, yaw, pitch, lids=lids)
        eye = measure_eye(img, lab, M.px_per_mm)
        P, L = geometry(M, yaw, pitch)[1], geometry(M, yaw, pitch)[0]
        lm = measure_lids_relaxed(lab, M.px_per_mm)
        assert lm.ok and lm.proxy, lm.reason
        cx0, cy0 = M.center_px
        up = cy0 - R_PX + 0.5 * 2 * R_PX + lids.curvature * (L[0] - cx0) ** 2 / (2.0 * R_PX)
        errs.append(abs(lm.mrd1_mm - (L[1] - up) / M.px_per_mm))
        normal_eye = measure_lids(render_labels(M, 0, 0, lids=Lids(cover_upper=0.12, cover_lower=0.08)), geometry(M, 0, 0)[1], M.px_per_mm)
        d = decide_ptosis(lm, normal_eye, M.px_per_mm)
        assert d["decision"] == "refer" and d["proxy_eyes"] == ["OD"]
    assert max(errs) < 0.1, errs


def test_fr12_relaxed_path_never_supports_normal_and_refuses_blink():
    from core.decision.ptosis_rules import decide_ptosis
    from core.modules.ptosis import measure_lids_relaxed
    lab = render_labels(M, 0, 0, lids=Lids(cover_upper=0.12, cover_lower=0.08))
    lm = measure_lids_relaxed(lab, M.px_per_mm)
    assert lm.ok and lm.proxy
    assert decide_ptosis(lm, lm, M.px_per_mm)["decision"] == "inconclusive"
    blink = render_labels(M, 0, 0, lids=Lids(cover_upper=0.97, cover_lower=0.4))
    assert not measure_lids_relaxed(blink, M.px_per_mm).ok
