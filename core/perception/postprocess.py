"""معالجة لاحقة لقناع التقسيم (FR-08) قبل أي قياس هندسي. تُستعمل في التقييم والتشغيل معاً (قاعدة 12).

سبب وجودها (تشخيص التشغيل 3): 97 من 856 رقعة تحقق (11%) فيها قزحية متنبَّأة بأكثر من مكوّن واحد، وكلها تقريباً أسوأ العينات
(خطأ حافة 16 إلى 26 بكسل) بينما الوسيط نحو 1 بكسل. القزحية جسم واحد متصل، فنُبقي أكبر مكوّن متصل منها ونحذف الجزر.
الصلبة والجفن قد يكونان قطعتين طبيعياً (جانبا القزحية، أو الجفنان)، فلا نقتصر على أكبر مكوّن بل نحذف الفتات الأصغر من نسبة من الأكبر.
تنبيه: إن كانت الجزيرة الخاطئة أكبر من القزحية الحقيقية (نادر) فالمعالجة تختار الخاطئة؛ لذلك تُرفق دالة تقيس ذلك للإبلاغ.
"""
from __future__ import annotations

import cv2
import numpy as np

IRIS, SCLERA, LID = 2, 1, 3        # معرّفات الفئات في CLASSES = [background, sclera, iris, lid]


def components(mask: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(خريطة المكونات، مساحاتها بدءاً من المكوّن 1)."""
    n, lab, st, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    return lab, st[1:, cv2.CC_STAT_AREA] if n > 1 else np.zeros(0, int)


def keep_largest(mask: np.ndarray) -> np.ndarray:
    lab, areas = components(mask)
    if len(areas) <= 1:
        return mask.astype(bool)
    return lab == (1 + int(np.argmax(areas)))


def drop_small(mask: np.ndarray, min_frac_of_largest: float = 0.15) -> np.ndarray:
    lab, areas = components(mask)
    if len(areas) <= 1:
        return mask.astype(bool)
    keep = [i + 1 for i, a in enumerate(areas) if a >= min_frac_of_largest * areas.max()]
    return np.isin(lab, keep)


def clean_label_map(pred: np.ndarray, min_frac_of_largest: float = 0.15) -> np.ndarray:
    """يرجع خريطة فئات منظّفة: القزحية أكبر مكوّن فقط، والصلبة والجفن بلا فتات. ما أُزيل يصير خلفية (0)."""
    out = pred.copy()
    iris = pred == IRIS
    out[iris & ~keep_largest(iris)] = 0
    for c in (SCLERA, LID):
        m = pred == c
        out[m & ~drop_small(m, min_frac_of_largest)] = 0
    return out


def n_iris_components(pred: np.ndarray) -> int:
    return len(components(pred == IRIS)[1])
