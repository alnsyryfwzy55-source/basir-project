"""محاكاة تدلي الجفن العلوي على صورة عين حقيقية بقناعها: صورة وقناع جديدان وحقيقة مرجعية لحافة الجفن (تدريب/تحقق بتغطية معروفة).

الفكرة: ينزلق الجفن العلوي (الجلد والرموش) لأسفل بمقدار Δ(x) = cover × قطر القزحية × ملف الشكل (أكبر عند مركز القزحية)، ويُضغط الجلد فوقه
تدريجياً حتى يعود الحاجب ثابتاً. ما تحت الحافة الجديدة يبقى كما هو. يُحوَّل القناع بالتشويه نفسه (أقرب جار) فيبقى مطابقاً للصورة.
هذه **محاكاة** لا مرضى حقيقيون: تُذكر كذلك في كل تقرير ولا تُستعمل دليل بوابة. قيود: لا تغير شكل الحافة الدقيق ولا طيات الجفن ولا الظل.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

SCLERA, IRIS, LID = 1, 2, 3


@dataclass
class LidSim:
    image: np.ndarray
    labels: np.ndarray
    cover: float
    margin_y: np.ndarray           # حافة الجفن العلوي الجديدة لكل عمود (NaN خارج فتحة العين)
    old_margin_y: np.ndarray
    iris_width_px: float
    delta_px: np.ndarray


def _upper_margin(labels: np.ndarray) -> np.ndarray:
    is_open = np.isin(labels, (SCLERA, IRIS))
    has = is_open.any(0)
    top = np.where(has, is_open.argmax(0).astype(np.float32) - 0.5, np.nan)
    return top


def lower_upper_lid(image: np.ndarray, labels: np.ndarray, cover: float, fade: float = 1.2) -> LidSim:
    """cover: نسبة نزول الحافة عند مركز القزحية من قطرها (0 إلى 0.6)."""
    if image.shape[:2] != labels.shape:
        raise ValueError("image and labels must have the same height and width")
    if not 0.0 <= cover <= 0.6:
        raise ValueError("cover must be in [0, 0.6]")
    iris = labels == IRIS
    if iris.sum() < 100:
        raise ValueError("no iris in the labels")
    ys, xs = np.where(iris)
    D = float(xs.max() - xs.min() + 1)                                       # عرض القزحية (قطر)
    cx = float(np.median(xs))
    top = _upper_margin(labels)
    cols = np.where(~np.isnan(top))[0]
    if cols.size < 10:
        raise ValueError("no eye opening in the labels")
    x0, x1 = cols.min(), cols.max()
    xx = np.arange(labels.shape[1], dtype=np.float32)
    half = max(cx - x0, x1 - cx, 1.0)
    profile = np.exp(-(((xx - cx) / (0.8 * half)) ** 2))                    # أكبر نزول فوق القزحية
    taper = np.sin(np.pi * np.clip((xx - x0) / max(x1 - x0, 1.0), 0.0, 1.0)) ** 0.5     # صفر عند زاويتي العين: لا درج في الحافة
    profile = profile * taper
    profile[(xx < x0) | (xx > x1)] = 0.0
    delta = cover * D * profile
    top_f = np.interp(xx, cols, top[cols]).astype(np.float32)                # حافة مستوفاة لكل الأعمدة
    h, w = labels.shape
    yy = np.arange(h, dtype=np.float32)[:, None]
    wgt = np.clip(1.0 - (top_f[None, :] - yy) / (fade * D), 0.0, 1.0)         # 1 عند الحافة وما تحتها، يتلاشى للأعلى
    src_y = yy - delta[None, :] * wgt
    below = yy >= (top_f + delta)[None, :]
    src_y = np.where(below, yy, src_y)                                       # ما تحت الحافة الجديدة لا يتحرك
    map_x = np.broadcast_to(xx[None, :], (h, w)).astype(np.float32)
    map_y = np.broadcast_to(src_y, (h, w)).astype(np.float32)
    img2 = cv2.remap(image, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    lab2 = cv2.remap(labels, map_x, map_y, cv2.INTER_NEAREST, borderMode=cv2.BORDER_REPLICATE)
    new_top = np.where(np.isnan(top), np.nan, top + delta)
    return LidSim(img2, lab2, cover, new_top, top, D, delta)
