"""يصدّر أوزان نموذج التقسيم (PyTorch) إلى ONNX كي يعمل التشغيل بلا PyTorch (OpenCV فقط): python -m tools.export_onnx model_best.pt model.onnx [--base 32]

يتحقق بعد التصدير من تطابق المخرجات مع PyTorch على دخل عشوائي ثابت البذرة، ويطبع SHA-256 للملفين. يحتاج torch وonnx (على جهاز التطوير فقط)."""
from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path


def export(weights: str, out: str, base: int = 32, size: int = 256) -> dict:
    import cv2
    import numpy as np
    import torch

    from core.perception.unet import UNet
    m = UNet(3, 4, base=base)
    m.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
    m.eval()
    g = torch.Generator().manual_seed(0)
    x = torch.rand(1, 3, size, size, generator=g)
    torch.onnx.export(m, x, out, input_names=["x"], output_names=["logits"], opset_version=13, dynamo=False)
    net = cv2.dnn.readNetFromONNX(out)
    net.setInput(x.numpy())
    y = net.forward()
    ref = m(x).detach().numpy()
    diff = float(np.abs(y - ref).max())
    agree = float((y.argmax(1) == ref.argmax(1)).mean())
    if diff > 1e-3 or agree < 0.999:
        raise SystemExit(f"ONNX output differs from PyTorch (max diff {diff}, agreement {agree}): refusing")
    sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
    return {"weights_sha256": sha(weights), "onnx_sha256": sha(out), "max_abs_diff": diff, "argmax_agreement": agree}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("weights"); ap.add_argument("out"); ap.add_argument("--base", type=int, default=32)
    a = ap.parse_args()
    print(export(a.weights, a.out, a.base))
