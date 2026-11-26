import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("onnx")

from core.perception.onnx_segmenter import OnnxSegmenter, load_segmenter
from core.perception.segmenter import Segmenter
from core.perception.unet import UNet
from tools.export_onnx import export


def _setup(tmp_path):
    torch.manual_seed(0)
    m = UNet(3, 4, base=4)
    w = tmp_path / "w.pt"; torch.save(m.state_dict(), w)
    o = tmp_path / "m.onnx"
    info = export(str(w), str(o), base=4)
    return w, o, info


def test_fr08_onnx_export_verifies_and_labels_match_pytorch_on_patches(tmp_path):
    w, o, info = _setup(tmp_path)
    assert info["argmax_agreement"] >= 0.999 and info["max_abs_diff"] < 1e-3 and len(info["onnx_sha256"]) == 64
    a, b = Segmenter(str(w), base=4), OnnxSegmenter(o)
    rng = np.random.default_rng(1)
    for h, wd in ((300, 400), (512, 256)):
        p = rng.integers(0, 255, (h, wd, 3), dtype=np.uint8)
        la, lb = a.labels(p, clean=False), b.labels(p, clean=False)
        assert la.shape == lb.shape == (h, wd) and float((la == lb).mean()) > 0.995


def test_fr08_load_segmenter_picks_by_extension_and_validates_inputs(tmp_path):
    w, o, _ = _setup(tmp_path)
    assert isinstance(load_segmenter(o), OnnxSegmenter)
    with pytest.raises(FileNotFoundError):
        OnnxSegmenter(tmp_path / "missing.onnx")
    with pytest.raises(ValueError):
        OnnxSegmenter(o).labels(np.zeros((10, 10), np.uint8))
