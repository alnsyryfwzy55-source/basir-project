"""صور توضيحية لجلسة الفحص (للفاحص والتقرير): تقسيم العين، خريطة ثقة النموذج، وقصّتا العينين. للعرض والتفسير فقط؛ القياس على الأصل (قاعدة 11).

seg.jpg: ألوان القزحية والصلبة والجفن مع حدودها. conf.jpg: خريطة حرارية لعدم يقين النموذج (أحمر = أقل ثقة).
crop_od.jpg وcrop_os.jpg: كل عين مقرّبة من الصورة الأصلية بدقتها، يسار الصورة = العين اليمنى للمفحوص (OD).
"""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from core.perception.onnx_segmenter import labels_and_confidence
from core.modules.anterior import redness_map
from core.perception.postprocess import IRIS, LID, SCLERA

COLORS = {IRIS: (230, 134, 47), SCLERA: (102, 209, 255), LID: (107, 107, 255)}              # BGR
MAX_SIDE = 1600


def _overlay(small: np.ndarray, lab: np.ndarray) -> np.ndarray:
    out = small.astype(np.float32)
    for cls, col in COLORS.items():
        m = lab == cls
        out[m] = out[m] * 0.55 + np.array(col, np.float32) * 0.45
    out = out.astype(np.uint8)
    for cls in (IRIS, LID):
        cs, _ = cv2.findContours((lab == cls).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(out, cs, -1, (255, 255, 255), max(1, small.shape[1] // 900))
    return out


def _heat(small: np.ndarray, conf: np.ndarray) -> np.ndarray:
    u = np.clip((1.0 - conf) / 0.5, 0, 1)                                       # 0 = واثق تماماً، 1 = غير واثق
    heat = cv2.applyColorMap((u * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    a = (0.10 + 0.70 * u)[..., None]
    return (small * (1 - a) + heat * a).astype(np.uint8)


def _redmap(small: np.ndarray, lab: np.ndarray) -> np.ndarray:
    """خريطة احمرار بياض العين: ألوان دافئة = احمرار أعلى. تُلوَّن الصلبة فقط، وباقي الصورة يبقى كما هو."""
    r = np.clip((redness_map(small) - 0.00) / 0.20, 0, 1)
    heat = cv2.applyColorMap((r * 255).astype(np.uint8), cv2.COLORMAP_JET)
    m = cv2.GaussianBlur((lab == SCLERA).astype(np.float32), (0, 0), 1.5)[..., None] * 0.78
    return (small * (1 - m) + heat * m).astype(np.uint8)


def _crop(img: np.ndarray, cx: float, cy: float, a: float, b: float) -> np.ndarray | None:
    H, W = img.shape[:2]
    rx, ry = 2.6 * a, 1.9 * b
    x0, x1, y0, y1 = int(max(cx - rx, 0)), int(min(cx + rx, W)), int(max(cy - ry, 0)), int(min(cy + ry, H))
    if x1 - x0 < 20 or y1 - y0 < 20:
        return None
    c = img[y0:y1, x0:x1]
    k = min(1.0, 720 / c.shape[1])
    return cv2.resize(c, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else c


def build_visuals(photo: Path, doc: dict, seg, out: Path) -> dict[str, str]:
    """يكتب الصور في out ويرجع {الاسم: اسم الملف}. أي فشل جزئي لا يمنع الباقي."""
    img = cv2.imread(str(photo))
    if img is None:
        return {}
    out.mkdir(parents=True, exist_ok=True)
    H, W = img.shape[:2]
    k = min(1.0, MAX_SIDE / max(H, W))
    small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else img
    sW = small.shape[1]
    made: dict[str, str] = {}
    try:
        labs, confs = [], []
        for x0, x1 in ((0, sW // 2), (sW // 2, sW)):
            lab, conf = labels_and_confidence(seg, small[:, x0:x1])
            labs.append(lab)
            confs.append(conf)
        lab, conf = np.hstack(labs), np.hstack(confs)
        cv2.imwrite(str(out / "seg.jpg"), _overlay(small, lab), [cv2.IMWRITE_JPEG_QUALITY, 88])
        cv2.imwrite(str(out / "conf.jpg"), _heat(small, conf), [cv2.IMWRITE_JPEG_QUALITY, 88])
        cv2.imwrite(str(out / "red.jpg"), _redmap(small, lab), [cv2.IMWRITE_JPEG_QUALITY, 88])
        made.update(seg="seg.jpg", conf="conf.jpg", red="red.jpg")
    except Exception:
        pass
    for name, key, x0 in (("crop_od.jpg", "image_left_eye", 0), ("crop_os.jpg", "image_right_eye", W // 2)):
        lim = (doc.get("eyes", {}).get(key) or {}).get("limbus")
        if lim:
            c = _crop(img, lim[0] + x0, lim[1], lim[2], lim[3])
            if c is not None:
                cv2.imwrite(str(out / name), c, [cv2.IMWRITE_JPEG_QUALITY, 90])
                made["crop_od" if "od" in name else "crop_os"] = name
    return made
