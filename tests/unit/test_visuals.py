"""صور توضيحية للجلسة (تقسيم، خريطة ثقة، قصّات): تُكتب وتُقرأ، وفشل جزء لا يمنع الباقي."""
import cv2
import numpy as np

from core.perception import onnx_segmenter as osg
from core.report import visuals


class FakeNet:
    def __init__(self):
        self.x = None

    def setInput(self, x):
        self.x = x

    def forward(self):
        lg = np.zeros((1, 3, 256, 256), np.float32)
        lg[0, 0] += 2.0
        lg[0, 2, 96:160, 96:160] = 4.0                                          # قزحية
        return lg


class FakeSeg:
    net = FakeNet()

    def _blob(self, bgr):
        return np.zeros((1, 3, 256, 256), np.float32)

    def labels(self, bgr, clean=True):
        lab = np.zeros(bgr.shape[:2], np.uint8)
        h, w = lab.shape
        lab[h // 3: 2 * h // 3, w // 3: 2 * w // 3] = 2
        lab[: h // 6] = 3
        return lab


def test_labels_and_confidence_in_zero_one_and_patch_size():
    lab, conf = osg.labels_and_confidence(FakeSeg(), np.zeros((120, 200, 3), np.uint8))
    assert lab.shape == conf.shape == (120, 200) and 0 < conf.min() <= conf.max() <= 1.0


def test_build_visuals_writes_images_and_crops(tmp_path):
    img = np.random.default_rng(0).integers(0, 255, (600, 1000, 3), dtype=np.uint8)
    cv2.imwrite(str(tmp_path / "p.jpg"), img)
    doc = {"eyes": {"image_left_eye": {"limbus": [250, 300, 60, 60, 0]}, "image_right_eye": {"limbus": [250, 300, 60, 60, 0]}}}
    made = visuals.build_visuals(tmp_path / "p.jpg", doc, FakeSeg(), tmp_path / "o")
    assert set(made) == {"seg", "conf", "red", "crop_od", "crop_os"}
    for f in made.values():
        assert cv2.imread(str(tmp_path / "o" / f)) is not None


def test_build_visuals_survives_bad_input(tmp_path):
    assert visuals.build_visuals(tmp_path / "missing.jpg", {}, FakeSeg(), tmp_path / "o") == {}
