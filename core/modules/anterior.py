"""فحوص الجزء الأمامي من صورة واحدة للعينين (FR-12 امتداد): احمرار الصلبة وتغطية الجفن العلوي للقزحية وارتفاع شق الجفن.

كلها على الإطار الأصلي (قاعدة 11) وتعتمد على قناع التقسيم وقياسات الحوف والجفن الموجودة. العتبات في configs/anterior_v1.yaml.
مؤشر الاحمرار نسبي بين العينين أولاً (نفس الصورة والإضاءة) ومطلق بعتبة محافظة تتحمل انزياح توازن الأبيض نحو ±5%.
"""
from __future__ import annotations

import math
from pathlib import Path

import cv2
import numpy as np
import yaml

from core.perception.postprocess import SCLERA

CFG = Path(__file__).resolve().parents[2] / "configs" / "anterior_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CFG).read_text(encoding="utf-8"))


def sclera_pixels(patch_bgr: np.ndarray, labels: np.ndarray, limbus, cfg: dict | None = None) -> np.ndarray:
    """قناع بكسلات الصلبة النظيفة: بلا الجفن والرموش واللمعة وهالة الحوف."""
    cfg = cfg or load_cfg()
    m = (labels == SCLERA).astype(np.uint8)
    R = 0.0
    if limbus is not None:
        R = float(np.mean(limbus[2:4]))
    k = max(3, int(R * 0.05) | 1) if R else 5
    m = cv2.erode(m, np.ones((k, k), np.uint8)) > 0
    f = patch_bgr.astype(np.float32)
    luma = 0.299 * f[..., 2] + 0.587 * f[..., 1] + 0.114 * f[..., 0]
    m &= (luma < 245) & (luma > 50)                                             # لمعة الفلاش المحروقة والرموش الداكنة
    if limbus is not None and R > 0:
        yy, xx = np.ogrid[: m.shape[0], : m.shape[1]]
        m &= ((xx - limbus[0]) ** 2 + (yy - limbus[1]) ** 2) > (cfg["redness"]["halo_iris_radii"] * R) ** 2
    return m


def redness_map(patch_bgr: np.ndarray) -> np.ndarray:
    """(R − G) / (R + G + B) لكل بكسل: لا يتأثر بشدة الإضاءة، ويرتفع مع الأوعية الحمراء."""
    f = patch_bgr.astype(np.float32)
    return (f[..., 2] - f[..., 1]) / (f.sum(-1) + 1e-6)


def redness_index(patch_bgr: np.ndarray, labels: np.ndarray, limbus, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    m = sclera_pixels(patch_bgr, labels, limbus, cfg)
    n = int(m.sum())
    if n < cfg["redness"]["min_sclera_px"]:
        return {"ok": False, "reason": f"sclera_too_small ({n} px)", "n_px": n}
    r = redness_map(patch_bgr)[m]
    f = patch_bgr.astype(np.float32)[m]
    return {"ok": True, "index": float(100.0 * r.mean()), "p90": float(100.0 * np.percentile(r, 90)), "n_px": n, "rg_ratio": float(f[:, 2].mean() / max(f[:, 1].mean(), 1e-6))}


def vertical_halfextent(limbus) -> float:
    """نصف الامتداد الرأسي لإهليلج الحوف (a, b نصفا المحورين، theta الدوران بالدرجات)."""
    a, b, th = float(limbus[2]), float(limbus[3]), math.radians(float(limbus[4]))
    return math.sqrt((a * math.sin(th)) ** 2 + (b * math.cos(th)) ** 2)


def lid_coverage(limbus, upper_margin_y: float | None, px_per_mm: float, cfg: dict | None = None) -> dict:
    """كم ملم يغطي الجفن العلوي من أعلى القزحية (موجب) أو كم ملم يظهر من الصلبة فوق القزحية (سالب)، مع عدم اليقين."""
    cfg = cfg or load_cfg()
    if limbus is None or upper_margin_y is None or px_per_mm <= 0:
        return {"ok": False, "reason": "missing limbus or lid margin"}
    top = float(limbus[1]) - vertical_halfextent(limbus)
    cover = (float(upper_margin_y) - top) / px_per_mm
    r_mm = vertical_halfextent(limbus) / px_per_mm
    u = math.sqrt((1.5 / px_per_mm) ** 2 + (cfg["lid_height"]["limbus_rel_sigma"] * r_mm) ** 2)
    return {"ok": True, "cover_mm": float(cover), "u_mm": float(u)}
