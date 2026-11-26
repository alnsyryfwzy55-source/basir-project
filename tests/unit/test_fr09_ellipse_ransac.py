import numpy as np
import pytest

from core.geometry.ellipse import fit_ellipse_ransac
from core.geometry.eye_target import fit_limbus, fit_pupil, glint_to_limbus_vector
from synthetic.eye_target import EyeSpec, render


def _pts(n=120, c=(320.3, 240.7), ab=(100.0, 96.0), ang=4.0, noise=0.08, seed=1):
    rng = np.random.default_rng(seed)
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    a = np.deg2rad(ang)
    x, y = ab[0] * np.cos(t), ab[1] * np.sin(t)
    p = np.stack([c[0] + x * np.cos(a) - y * np.sin(a), c[1] + x * np.sin(a) + y * np.cos(a)], 1)
    return p + rng.normal(0, noise, p.shape)


def test_fr09_ransac_recovers_clean_ellipse():
    e = fit_ellipse_ransac(_pts())
    assert np.hypot(e.center[0] - 320.3, e.center[1] - 240.7) < 0.05
    assert e.n_inliers >= 115


def test_fr09_ransac_survives_30_percent_outliers_where_least_squares_does_not():
    import cv2
    p = _pts()
    rng = np.random.default_rng(2)
    bad = rng.choice(len(p), 36, replace=False)
    p[bad] += rng.uniform(-14, 14, (36, 2)) + 6.0
    e = fit_ellipse_ransac(p, radius_hint=100)
    err_r = np.hypot(e.center[0] - 320.3, e.center[1] - 240.7)
    (cx, cy), _, _ = cv2.fitEllipse(p.astype(np.float32))
    err_ls = np.hypot(cx - 320.3, cy - 240.7)
    assert err_r < 0.2 and err_ls > 3 * err_r


def test_fr09_ransac_is_deterministic():
    p = _pts(); p[::7] += 9.0
    a, b = fit_ellipse_ransac(p), fit_ellipse_ransac(p)
    assert a == b


def test_fr09_refuses_when_no_ellipse_exists():
    rng = np.random.default_rng(3)
    with pytest.raises(ValueError):
        fit_ellipse_ransac(rng.uniform(0, 400, (80, 2)), radius_hint=100)
    with pytest.raises(ValueError):
        fit_ellipse_ransac(_pts(10))


def test_fr09_limbus_with_eyelid_and_lashes_is_subpixel():
    rng = np.random.default_rng(4)
    errs = []
    for i in range(15):
        c = (320 + rng.uniform(-1, 1), 240 + rng.uniform(-1, 1))
        s = EyeSpec(c, (100.0, 97.0), 3.0, (c[0] + 7, c[1] - 4))
        img = render(s, noise_sigma=2.0, blur_sigma=0.8, rng=rng)
        img[:int(c[1] - 60), :] = 185                      # جفن علوي يقطع أعلى القزحية
        for x in range(int(c[0]) - 60, int(c[0]) + 60, 6):  # رموش داكنة
            img[int(c[1] - 62):int(c[1] - 40), x:x + 2] = 30
        lim = fit_limbus(img, (320, 240), 100)
        errs.append(np.hypot(lim.center[0] - c[0], lim.center[1] - c[1]))
    assert np.median(errs) < 0.5 and max(errs) < 1.5


def test_fr09_pupil_ellipse_and_glint_center_synthetic():
    rng = np.random.default_rng(5)
    c = (320.4, 240.6)
    s = EyeSpec(c, (100.0, 97.0), 3.0, (c[0] + 30, c[1] + 10), pupil_ratio=0.45)    # لمعة خارج الحدقة (فوق القزحية)
    img = render(s, noise_sigma=2.0, rng=rng)
    pup = fit_pupil(img, (320, 240), 45)
    assert np.hypot(pup.center[0] - c[0], pup.center[1] - c[1]) < 0.3
    assert sorted(pup.axes) == pytest.approx([97 * 0.45, 100 * 0.45], abs=0.6)
    (dx, dy), lim, g = glint_to_limbus_vector(img, (320, 240), 100)
    assert abs(dx - 30) < 0.4 and abs(dy - 10) < 0.4


def test_fr09_short_one_sided_arc_cannot_return_an_elongated_wrong_ellipse():
    """خلل وُجد من صور الأقنعة: قوس قصير من جهة واحدة كان يعطي بيضاوياً مستطيلاً (نسبة 1.41) ومركزه خاطئ بـ26 بكسل.
    الآن يُرفض بدل أن يُعاد رقم، والأقواس الأطول تبقى مقبولة."""
    rng = np.random.default_rng(0)

    def arc(span):
        t = np.deg2rad(np.linspace(180 - span, 180 + span, 60))
        return np.stack([200 + 60 * np.cos(t), 150 + 60 * np.sin(t)], 1) + rng.normal(0, 0.4, (60, 2))

    with pytest.raises(ValueError):
        fit_ellipse_ransac(arc(40), inlier_px=1.0, min_arc=0.0, max_aspect=1.25)
    for span in (70, 100):
        e = fit_ellipse_ransac(arc(span), inlier_px=1.0, min_arc=0.0, max_aspect=1.25)
        assert np.hypot(e.center[0] - 200, e.center[1] - 150) < 2.5 and max(e.axes) / min(e.axes) < 1.25
