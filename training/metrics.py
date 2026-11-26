"""مقاييس التقسيم: Dice، ومتوسط المسافة السطحية المتماثلة بالبكسل (خطأ الحافة، FR-08)."""
from __future__ import annotations

import cv2
import numpy as np


def dice(pred: np.ndarray, gt: np.ndarray) -> float:
    p, g = pred.astype(bool), gt.astype(bool)
    den = p.sum() + g.sum()
    return 1.0 if den == 0 else float(2 * (p & g).sum() / den)


def _boundary(mask: np.ndarray) -> np.ndarray:
    m = mask.astype(np.uint8)
    er = cv2.erode(m, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0)
    return (m - er).astype(bool)


def boundary_distance_px(pred: np.ndarray, gt: np.ndarray) -> float:
    """متوسط المسافة السطحية المتماثلة (بكسل) بين حافتي القناعين. nan إن غاب أحدهما."""
    bp, bg = _boundary(pred), _boundary(gt)
    if not bp.any() or not bg.any():
        return float("nan")
    d_to_g = cv2.distanceTransform((~bg).astype(np.uint8), cv2.DIST_L2, 3)
    d_to_p = cv2.distanceTransform((~bp).astype(np.uint8), cv2.DIST_L2, 3)
    return float((d_to_g[bp].mean() + d_to_p[bg].mean()) / 2)
