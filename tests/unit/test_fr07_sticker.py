import cv2
import numpy as np
import pytest

from core.calibration.sticker import detect_sticker


def _scene(diameter_px, center=(500.0, 400.0), size=(800, 1000), noise=0.0, seed=0):
    # دائرة داكنة بحافة ناعمة (مضادة للتعرّج) على خلفية فاتحة، مرسومة بدقة فرعية
    scale = 8
    big = np.full((size[0] * scale, size[1] * scale), 200, np.uint8)
    cv2.circle(
        big,
        (int(center[0] * scale), int(center[1] * scale)),
        int(diameter_px * scale / 2),
        40,
        -1,
        lineType=cv2.LINE_AA,
    )
    img = cv2.resize(big, (size[1], size[0]), interpolation=cv2.INTER_AREA)
    if noise:
        rng = np.random.default_rng(seed)
        img = np.clip(img + rng.normal(0, noise, img.shape), 0, 255).astype(np.uint8)
    return img


def test_fr07_px_per_mm_accuracy_within_2_percent():
    # قطر 10 ملم و220 بكسل = 22 بكسل/ملم
    r = detect_sticker(_scene(220.0), 10.0)
    assert r is not None
    assert abs(r.px_per_mm - 22.0) / 22.0 < 0.02


def test_fr07_center_subpixel():
    # المشهد مرسوم بإحداثيات المساحة (حافة البكسل = عدد صحيح)، بينما cv2 يرجع فهرس مركز البكسل،
    # فالمركز الحقيقي بلغة الفهرس = المرسوم - 0.5. هذا اصطلاح لا خطأ في الكاشف.
    truth = (500.3 - 0.5, 400.7 - 0.5)
    r = detect_sticker(_scene(220.0, center=(500.3, 400.7)), 10.0)
    assert r is not None
    assert abs(r.center[0] - truth[0]) < 0.15 and abs(r.center[1] - truth[1]) < 0.15


def test_fr07_works_with_sensor_noise():
    r = detect_sticker(_scene(220.0, noise=6.0), 10.0)
    assert r is not None
    assert abs(r.px_per_mm - 22.0) / 22.0 < 0.02


def test_fr07_returns_none_when_absent():
    blank = np.full((400, 400), 200, np.uint8)
    assert detect_sticker(blank, 10.0) is None


def test_fr07_rejects_strongly_elliptical_target():
    img = np.full((600, 800), 200, np.uint8)
    cv2.ellipse(img, (400, 300), (150, 90), 0, 0, 360, 40, -1, lineType=cv2.LINE_AA)
    assert detect_sticker(img, 10.0) is None


def test_fr07_rejects_too_small_target():
    assert detect_sticker(_scene(20.0), 10.0) is None


def test_fr07_color_input_rejected():
    with pytest.raises(ValueError):
        detect_sticker(np.zeros((10, 10, 3), np.uint8), 10.0)


def test_fr07_sticker_scale_rejects_implausible_and_accepts_good():
    from core.calibration.sticker import sticker_scale
    assert sticker_scale(_scene(260.0), 10.0).px_per_mm == pytest.approx(26.0, rel=0.02)
    assert sticker_scale(_scene(60.0), 10.0) is None            # 6 بكسل/ملم: لا يصلح لمقرّب العين
    assert sticker_scale(np.full((800, 1000), 200, np.uint8), 10.0) is None
