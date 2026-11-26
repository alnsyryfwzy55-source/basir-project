"""استدلال نموذج التقسيم على رقعة عين (FR-08): تحميل آمن للأوزان، معالجة مسبقة، تنبؤ، تكبير إلى حجم الرقعة، ثم تنظيف أكبر مكوّن للقزحية.

نفس المعالجة المسبقة التي دُرّب بها النموذج (تصغير INTER_AREA إلى size، RGB/255، وCLAHE على L إن دُرّب به فقط: ADR-06). الأوزان تُحمَّل بـ
`weights_only=True` دائماً (ملفات pickle غير موثوقة). الفئات: 0 خلفية، 1 صلبة، 2 قزحية+حدقة، 3 جفن.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from core.perception.postprocess import clean_label_map


class Segmenter:
    def __init__(self, weights_path: str | Path, base: int = 32, size: int = 256, device: str = "cpu", clahe: bool = False):
        try:
            import torch
        except ImportError as err:                       # pragma: no cover
            raise RuntimeError("PyTorch is required for segmentation inference") from err
        from core.perception.unet import UNet
        self._torch, self.size, self.clahe, self.device = torch, size, clahe, device
        self.model = UNet(3, 4, base=base).to(device)
        state = torch.load(str(weights_path), map_location=device, weights_only=True)
        self.model.load_state_dict(state)                # يرفع خطأً صريحاً إن اختلفت البنية (لا تحميل جزئي)
        self.model.eval()

    def _prep(self, bgr: np.ndarray):
        img = cv2.resize(bgr, (self.size, self.size), interpolation=cv2.INTER_AREA)
        if self.clahe:
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            lab[..., 0] = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(lab[..., 0])
            img = cv2.cvtColor(lab, cv2.COLOR_LAB2BGR)
        x = np.ascontiguousarray(img[..., ::-1].transpose(2, 0, 1)).astype(np.float32) / 255.0
        return self._torch.from_numpy(x).unsqueeze(0).to(self.device)

    def labels(self, bgr_patch: np.ndarray, clean: bool = True) -> np.ndarray:
        """خريطة فئات uint8 بحجم الرقعة المُدخلة (القياس النهائي يبقى على الإطار الأصلي: القناع وسيط فقط)."""
        if bgr_patch.ndim != 3 or bgr_patch.shape[2] != 3:
            raise ValueError("expected a BGR image patch (H, W, 3)")
        torch = self._torch
        with torch.no_grad():
            lg = self.model(self._prep(bgr_patch))
            lg = torch.nn.functional.interpolate(lg, size=bgr_patch.shape[:2], mode="bilinear", align_corners=False)
            pred = lg.argmax(1)[0].cpu().numpy().astype(np.uint8)
        return clean_label_map(pred) if clean else pred
