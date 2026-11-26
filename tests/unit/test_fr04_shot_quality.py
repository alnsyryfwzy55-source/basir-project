"""FR-04: فحص كل صورة بدقتها الكاملة على الخادم (core/quality/shot_quality). يستعمل صوراً اصطناعية لا بيانات أشخاص."""
import cv2
import numpy as np
import pytest

from core.quality import shot_quality as sq


class FakeSeg:
    """قناع اصطناعي: قزحية دائرية لكل نصف صورة (بدل النموذج الحقيقي)."""
    def __init__(self, per_half):
        self.per_half, self.i = per_half, 0

    def labels(self, patch, clean=True):
        spec = self.per_half[self.i % len(self.per_half)]
        self.i += 1
        h, w = patch.shape[:2]
        lab = np.zeros((h, w), np.uint8)
        if spec is None:
            return lab
        cx, cy, r = spec
        cv2.ellipse(lab, (int(w * cx), int(h * cy)), (int(w * 0.62), int(h * 0.35)), 0, 0, 360, 1, -1)
        cv2.circle(lab, (int(w * cx), int(h * cy)), r, 2, -1)
        return lab


def test_unreadable_and_no_eyes():
    assert sq.check_shot(None, FakeSeg([None])).reasons == ["unreadable"]
    v = sq.check_shot(np.full((900, 1200, 3), 120, np.uint8), FakeSeg([None, None]))
    assert not v.accepted and v.reasons == ["no_eyes"]


def test_decode_rejects_garbage():
    assert sq.decode(b"not an image") is None


def test_reason_codes_have_arabic_text():
    for r in ("unreadable", "no_eyes", "one_eye", "eyes_cut", "low_res", "tilt", "eyes_closed", "no_glint", "blur", "dark", "burnt"):
        assert r in sq.REASONS_AR


def test_config_is_versioned_draft_and_has_no_gaze_check():
    cfg = sq.load_cfg()
    assert cfg["version"] == "platform_quality_v1" and cfg["status"] == "DRAFT"
    assert "gaze" not in str(cfg["geometry"]).lower()        # الحول/التدلي إشارة مرضية لا تُرفض (ADR-33 بند 7)


def test_sharpness_metric_is_resolution_independent_and_drops_with_blur():
    rng = np.random.default_rng(1)
    g = cv2.GaussianBlur((rng.random((600, 800)) * 255).astype(np.uint8), (0, 0), 1.2)
    sharp = sq.normalized_sharpness(g, 400, 300, 100, 64)
    blurred = sq.normalized_sharpness(cv2.GaussianBlur(g, (0, 0), 4), 400, 300, 100, 64)
    assert sharp > 5 * blurred


def test_live_check_without_eyes_gives_hint():
    out = sq.live_check(np.full((720, 960, 3), 100, np.uint8), FakeSeg([None, None]), 4000)
    assert out["eyes"] == 0 and out["hints"] == ["no_eyes"]
