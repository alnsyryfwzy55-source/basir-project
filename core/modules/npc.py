"""نقطة التقارب القريبة (FR-16): مسافة هدف يقترب من الأنف عند فقدان إحدى العينين التقارب.

المتوقع لكل عين: دوران نحو الأنف بالنسبة لخط العين-الكاميرا = atan(IPD/2 ÷ d) − atan(IPD/2 ÷ D) (الهدف على خط المنتصف على مسافة d، والكاميرا على D).
نقص التقارب لكل عين = المتوقع − المقيس (درجات منشور). انكسار = نقص > العتبة متواصلاً ≥ min_hold_s؛ المسافة المرافقة = d(t) عند بدايته (الهدف بسرعة ثابتة).
لا قرار هنا: لا حد منشور في المواصفات للنقطة الطبيعية (تُبلَّغ المسافة والعين فقط).
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load(_CFG.read_text(encoding="utf-8") if path is None else path.read_text(encoding="utf-8"))["npc"]


def expected_nasal_pd(d_mm, ipd_half_mm: float, camera_mm: float):
    d = np.asarray(d_mm, float)
    return 100.0 * np.tan(np.arctan(ipd_half_mm / d) - math.atan(ipd_half_mm / camera_mm))


def npc_break(t_s, nasal_od_pd, nasal_os_pd, target_start_mm: float, target_speed_mm_s: float, ipd_half_mm: float, camera_mm: float,
              fps: float, cfg: dict | None = None) -> dict:
    cfg = cfg or load_cfg()
    t = np.asarray(t_s, float)
    d = target_start_mm - target_speed_mm_s * t
    if (d <= 0).any():
        raise ValueError("target distance must stay positive during the recording")
    exp = expected_nasal_pd(d, ipd_half_mm, camera_mm)
    deficit = {"OD": exp - np.asarray(nasal_od_pd, float), "OS": exp - np.asarray(nasal_os_pd, float)}
    need = int(round(cfg["min_hold_s"] * fps))
    best = None
    for eye, df in deficit.items():
        over = np.nan_to_num(df, nan=-1e9) > cfg["break_deficit_pd"]
        run = 0
        for i, o in enumerate(over):
            run = run + 1 if o else 0
            if run >= need:
                i0 = i - need + 1
                if best is None or i0 < best["frame"]:
                    best = {"eye": eye, "frame": i0, "t_s": float(t[i0]), "distance_mm": float(d[i0]), "deficit_pd": float(np.nanmax(df[i0:i + 1]))}
                break
    out = {"module": "npc", "break_found": best is not None, **(best or {}), "unit": "mm",
           "note": "no clinical decision: no consensus age-specific normal in the literature; reports distance and eye, with a descriptive reference only"}
    ref = cfg.get("receded_break_mm")
    if best is not None and ref:
        out["advisory"] = (f"break at {best['distance_mm']:.0f} mm is {'beyond' if best['distance_mm'] >= ref else 'within'} the {ref} mm reference "
                           "(CITT/EyeWiki cutoff for pre-presbyopes; 100 mm for presbyopes; age not known to the system)")
    return out
