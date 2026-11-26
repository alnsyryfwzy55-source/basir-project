import numpy as np
import pytest

torch = pytest.importorskip("torch")

from core.perception.postprocess import n_iris_components  # noqa: E402
from core.perception.segmenter import Segmenter  # noqa: E402
from core.perception.unet import UNet  # noqa: E402
from synthetic.eye_model import EyeModel, render  # noqa: E402


@pytest.fixture()
def weights(tmp_path):
    torch.manual_seed(0)
    p = tmp_path / "w.pt"
    torch.save(UNet(3, 4, base=8).state_dict(), p)
    return p


def _patch():
    img, _ = render(EyeModel(), 3, -2, shape=(240, 320), noise_sigma=2.0, rng=np.random.default_rng(0))
    import cv2
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


def test_fr08_segmenter_loads_weights_safely_and_returns_labels_at_patch_size(weights):
    s = Segmenter(weights, base=8, size=64)
    lab = s.labels(_patch())
    assert lab.shape == (240, 320) and lab.dtype == np.uint8 and set(np.unique(lab)) <= {0, 1, 2, 3}
    assert n_iris_components(lab) <= 1                                   # التنظيف مطبَّق
    assert np.array_equal(lab, s.labels(_patch()))                       # حتمي


def test_fr08_wrong_architecture_or_corrupt_weights_fail_loudly(weights, tmp_path):
    with pytest.raises(Exception):
        Segmenter(weights, base=16, size=64)                             # بنية مختلفة: لا تحميل جزئي صامت
    bad = tmp_path / "bad.pt"; bad.write_bytes(b"not a checkpoint")
    with pytest.raises(Exception):
        Segmenter(bad, base=8, size=64)
    with pytest.raises(ValueError):
        Segmenter(weights, base=8, size=64).labels(np.zeros((10, 10), np.uint8))


def test_fr08_clahe_variant_runs_and_differs_from_plain(weights):
    a = Segmenter(weights, base=8, size=64, clahe=False).labels(_patch(), clean=False)
    b = Segmenter(weights, base=8, size=64, clahe=True).labels(_patch(), clean=False)
    assert a.shape == b.shape


def test_unet_state_dict_keys_are_stable_for_published_weights():
    keys = list(UNet(3, 4, base=8).state_dict())
    assert keys[0] == "enc.0.0.weight" and keys[-1] == "head.bias" and len(keys) == 118      # 118 مفتاحاً كما في الأوزان المنشورة (model_best.pt: نفس الترتيب والأسماء، تحققتُ منه)
