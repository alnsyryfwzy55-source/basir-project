"""تدريب U-Net: البنية في core/perception/unet.py (مشتركة مع التشغيل، قاعدة 12) وهنا دالة الخسارة الخاصة بالتدريب."""
from __future__ import annotations

import torch
import torch.nn.functional as F

from core.perception.unet import UNet, _block  # noqa: F401  (إعادة تصدير لاستمرار عمل الدفاتر وسكربتات التدريب)


def soft_dice_loss(logits: torch.Tensor, target: torch.Tensor, n_classes: int, eps: float = 1e-6, ignore: int = 255):
    valid = (target != ignore)
    t = target.clone(); t[~valid] = 0
    p = torch.softmax(logits, 1) * valid.unsqueeze(1)
    oh = F.one_hot(t, n_classes).permute(0, 3, 1, 2).float() * valid.unsqueeze(1)
    inter = (p * oh).sum((0, 2, 3)); den = p.sum((0, 2, 3)) + oh.sum((0, 2, 3))
    return 1 - ((2 * inter + eps) / (den + eps)).mean()
