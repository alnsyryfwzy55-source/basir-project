import json

import cv2
import numpy as np

from core.perception.onnx_segmenter import OnnxSegmenter


def _zero_labels(patch):
    return np.zeros(patch.shape[:2], np.uint8)


def _factory():
    return _zero_labels


def test_nfr11_parallel_records_identical_to_serial(tmp_path):
    from core.io.video_frames import process_video          # داخل الاختبار: اختبار آخر يفرغ وحدات core من sys.modules فيختلف هوية الدوال المُنقولة
    p = tmp_path / "v.mp4"
    vw = cv2.VideoWriter(str(p), cv2.VideoWriter_fourcc(*"mp4v"), 30, (320, 120))
    rng = np.random.default_rng(0)
    for _ in range(14):
        vw.write(rng.integers(0, 255, (120, 320, 3), dtype=np.uint8))
    vw.release()
    a, fa, _ = process_video(str(p), _zero_labels, 40.0, 1, None, True, workers=1)
    b, fb, _ = process_video(str(p), _zero_labels, 40.0, 1, None, True, workers=2, label_factory=_factory)
    assert json.dumps(a, default=float) == json.dumps(b, default=float) and fa == fb and len(a) == 14      # NFR-02: الترتيب والقيم نفسها
    assert [r["frame"] for r in b] == sorted(r["frame"] for r in b)


def test_nfr11_parallel_requires_factory(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        list(__import__("core.io.video_frames", fromlist=["_stream"])._stream("x", 1, None, None, 40.0, True, 2, None))


def test_nfr11_difference_channel_argmax_equals_full_argmax():
    class Net:
        def __init__(self, lg):
            self.lg = lg
        def setInput(self, x):
            pass
        def forward(self):
            return self.lg[None]
    rng = np.random.default_rng(1)
    lg = rng.normal(size=(3, 16, 16)).astype(np.float32)
    lg[1, :4] = lg[0, :4]                                      # تعادل متعمد بين قناتين
    seg = OnnxSegmenter.__new__(OnnxSegmenter)
    seg.net, seg.size, seg.clahe = Net(lg), 16, False
    img = np.zeros((40, 52, 3), np.uint8)
    got = seg.labels(img, clean=False)
    ref = np.stack([cv2.resize(lg[c], (52, 40), interpolation=cv2.INTER_LINEAR) for c in range(3)]).argmax(0).astype(np.uint8)
    assert (got == ref).all()


def test_nfr11_labels_factory_is_picklable():
    import pickle
    from core.io.video_frames import labels_factory
    pickle.loads(pickle.dumps(labels_factory("w.onnx")))
