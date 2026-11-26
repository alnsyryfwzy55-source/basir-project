import hashlib
import os
from pathlib import Path

import numpy as np
import pytest

from core.perception.head_pose import (MODEL_SHA256, HeadPose, HeadPoseEstimator, euler_from_matrix, exceeds_limit, max_abs_limit)


def _rot(yaw, pitch, roll):
    y, p, r = np.radians([yaw, pitch, roll])
    Ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    Rx = np.array([[1, 0, 0], [0, np.cos(p), -np.sin(p)], [0, np.sin(p), np.cos(p)]])
    Rz = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    return Ry @ Rx @ Rz


@pytest.mark.parametrize("yaw,pitch,roll", [(0, 0, 0), (30, 10, -15), (-45, -20, 25), (60, 30, 40), (-10, 44, -44)])
def test_fr10_euler_roundtrip_and_scale_invariance(yaw, pitch, roll):
    m = np.eye(4); m[:3, :3] = _rot(yaw, pitch, roll) * 1.7; m[:3, 3] = [3, -2, -70]       # مقياس وانتقال لا يؤثران
    p = euler_from_matrix(m)
    assert (p.yaw_deg, p.pitch_deg, p.roll_deg) == pytest.approx((yaw, pitch, roll), abs=1e-6)


def test_fr10_rejects_improper_rotation():
    with pytest.raises(ValueError):
        euler_from_matrix(np.diag([1, 1, -1, 1]).astype(float))


def test_fr10_limit_comes_from_config_and_no_face_is_never_ok():
    assert max_abs_limit() == 10.0
    assert not exceeds_limit(HeadPose(3, -5, 9.9)) and exceeds_limit(HeadPose(0, 0, 10.5)) and exceeds_limit(HeadPose(-12, 0, 0))
    assert exceeds_limit(None)                              # لا وجه ← غير صالح (قاعدة 16)
    assert exceeds_limit(HeadPose(3, 3, 3), limit_deg=2)


# ---- اختبارات على صورة وجه حقيقية (تُتخطى إن غاب mediapipe أو النموذج أو skimage) ----
MODEL = os.environ.get("EYE_FACE_LANDMARKER_TASK")


@pytest.fixture(scope="module")
def est_and_image():
    pytest.importorskip("mediapipe")
    skimage = pytest.importorskip("skimage")
    if not MODEL or not Path(MODEL).exists():
        pytest.skip("EYE_FACE_LANDMARKER_TASK not set")
    assert hashlib.sha256(Path(MODEL).read_bytes()).hexdigest() == MODEL_SHA256, "unexpected model file"
    import cv2
    from skimage import data
    est = HeadPoseEstimator(MODEL)
    yield est, cv2.cvtColor(data.astronaut(), cv2.COLOR_RGB2BGR)
    est.close()


def test_fr10_real_face_is_detected_near_frontal(est_and_image):
    est, img = est_and_image
    p = est.estimate(img)
    assert p is not None and abs(p.yaw_deg) < 10 and abs(p.roll_deg) < 10


def test_fr10_in_plane_rotation_changes_roll_by_the_same_angle(est_and_image):
    """حقيقة مرجعية صحيحة لـroll فقط: تدوير الصورة داخل مستواها بزاوية معروفة (على وجه حقيقي واحد)."""
    import cv2
    est, img = est_and_image
    base = est.estimate(img).roll_deg
    h, w = img.shape[:2]
    for a in (-20, -10, 10, 20):
        rot = cv2.warpAffine(img, cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0), (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        p = est.estimate(rot)
        assert p is not None and abs((p.roll_deg - base) - a) < 2.0, (a, p.roll_deg - base)


def test_fr10_horizontal_flip_mirrors_roll_and_keeps_pitch(est_and_image):
    est, img = est_and_image
    a, b = est.estimate(img), est.estimate(img[:, ::-1].copy())
    assert abs(a.roll_deg + b.roll_deg) < 1.0 and abs(a.pitch_deg - b.pitch_deg) < 3.0 and abs(a.yaw_deg + b.yaw_deg) < 2.0


def test_fr10_non_face_returns_none_not_a_guess(est_and_image):
    est, _ = est_and_image
    assert est.estimate(np.full((240, 320, 3), 127, np.uint8)) is None
