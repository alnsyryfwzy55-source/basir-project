"""مقسّم ONNX بلا PyTorch: نفس المعالجة المسبقة واللاحقة لـ`Segmenter` لكن الاستدلال بـ`cv2.dnn` (OpenCV فقط، CPU).

للتشغيل على حاسوب بلا PyTorch (مثلاً بايثون جديد لا عجلات torch له). الأوزان تُصدَّر بـ`tools/export_onnx.py` مع تحقق من تطابقها مع PyTorch.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from core.perception.postprocess import clean_label_map


class OnnxSegmenter:
    def __init__(self, onnx_path: str | Path, size: int = 256, clahe: bool = False):
        if not Path(onnx_path).exists():
            raise FileNotFoundError(onnx_path)
        self.net = cv2.dnn.readNetFromONNX(str(onnx_path))
        self.size, self.clahe = size, clahe

    def _blob(self, bgr: np.ndarray) -> np.ndarray:
        img = cv2.resize(bgr, (self.size, self.size), interpolation=cv2.INTER_AREA)
        if self.clahe:
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
            img = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        x = np.ascontiguousarray(img[..., ::-1].transpose(2, 0, 1)).astype(np.float32) / 255.0
        return x[None]

    def labels(self, bgr_patch: np.ndarray, clean: bool = True) -> np.ndarray:
        if bgr_patch.ndim != 3 or bgr_patch.shape[2] != 3:
            raise ValueError("expected a BGR image patch (H, W, 3)")
        self.net.setInput(self._blob(bgr_patch))
        lg = self.net.forward()[0]                                              # [C, size, size]
        h, w = bgr_patch.shape[:2]
        # الرفع الخطي للوغاريتمات خطي، فـ resize(l_c) − resize(l_0) = resize(l_c − l_0): نرفع قناتي الفرق فقط (بدل الثلاث) ونقارن؛ نتيجة مطابقة لـ argmax الكامل
        if lg.shape[0] == 3:
            d1 = cv2.resize(lg[1] - lg[0], (w, h), interpolation=cv2.INTER_LINEAR)
            d2 = cv2.resize(lg[2] - lg[0], (w, h), interpolation=cv2.INTER_LINEAR)
            pred = np.where((d1 <= 0) & (d2 <= 0), 0, np.where(d2 > d1, 2, 1)).astype(np.uint8)
        else:
            up = np.stack([cv2.resize(lg[c], (w, h), interpolation=cv2.INTER_LINEAR) for c in range(lg.shape[0])])
            pred = up.argmax(0).astype(np.uint8)
        return clean_label_map(pred) if clean else pred


def _softmax_conf(lg: np.ndarray) -> np.ndarray:
    e = np.exp(lg - lg.max(0, keepdims=True))
    return (e.max(0) / e.sum(0)).astype(np.float32)


def labels_and_confidence(seg: "OnnxSegmenter", bgr_patch: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """القناع النظيف وخريطة الثقة (أعلى احتمال softmax لكل بكسل، 0..1) بحجم القطعة: للعرض والتفسير فقط، لا للقياس."""
    seg.net.setInput(seg._blob(bgr_patch))
    lg = seg.net.forward()[0]
    h, w = bgr_patch.shape[:2]
    conf = cv2.resize(_softmax_conf(lg), (w, h), interpolation=cv2.INTER_LINEAR)
    return seg.labels(bgr_patch), conf


def load_segmenter(weights: str | Path):
    """.onnx ← OnnxSegmenter (بلا torch)، وغير ذلك ← Segmenter (PyTorch)."""
    if str(weights).lower().endswith(".onnx"):
        return OnnxSegmenter(weights)
    from core.perception.segmenter import Segmenter
    return Segmenter(weights)
