"""قزحية صغيرة (≈21 بكسل كما في CelebAMask-HQ) وتغطية جفن متفاوتة: القطع الناقص مقابل الدائرة الاحتياطية (ADR-28، اصطناعي).

نولّد أقنعة التسميات بالنموذج الاصطناعي ثم نصغّرها (أقرب جار) إلى قطر قزحية ≈ 21 بكسل، ونقارن خطأ المركز والقطر ونسبة الرفض بالقاعدة بدون وبمع الدائرة الاحتياطية.

    python -m bench.limbus_small_iris
"""
import cv2
import numpy as np

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import fit_limbus_from_labels
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, geometry, render_labels

M = EyeModel()
POSES = [(0, 0), (4, -2), (-5, 3), (2, 4), (-3, -3), (6, 0)]
TARGET_DIAM = 21.0


def run(covers=(0.0, 0.15, 0.25, 0.35, 0.45), reps=3, seed=0):
    rng = np.random.default_rng(seed)
    scale = TARGET_DIAM / (2 * R_LIMBUS * M.px_per_mm)
    out = {}
    for cu in covers:
        stat = {False: {"n": 0, "fail": 0, "c": [], "r": []}, True: {"n": 0, "fail": 0, "c": [], "r": []}}
        for yaw, pitch in POSES:
            for k in range(reps):
                lids = Lids(cover_upper=cu, cover_lower=0.08, curvature=float(rng.uniform(0.2, 0.5)))
                lab = render_labels(M, yaw + rng.normal(0, 1), pitch + rng.normal(0, 1), lids=lids)
                L = geometry(M, yaw, pitch)[0]
                small = cv2.resize(lab, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
                for fb in (False, True):
                    stat[fb]["n"] += 1
                    try:
                        lim = fit_limbus_from_labels(small, circle_fallback=fb)
                    except MeasureError:
                        stat[fb]["fail"] += 1
                        continue
                    stat[fb]["c"].append(float(np.hypot(lim.center[0] - L[0] * scale, lim.center[1] - L[1] * scale)))
                    stat[fb]["r"].append(float(np.mean(lim.axes) / (R_LIMBUS * M.px_per_mm * scale) - 1))
        out[cu] = {("circle_fallback" if fb else "ellipse_only"): {
            "reject": round(s["fail"] / s["n"], 3), "center_err_px_med": round(float(np.median(s["c"])), 2) if s["c"] else None,
            "center_err_px_p95": round(float(np.percentile(s["c"], 95)), 2) if s["c"] else None,
            "radius_rel_err_med": round(float(np.median(s["r"])), 3) if s["r"] else None} for fb, s in stat.items()}
    return out


if __name__ == "__main__":
    for cu, v in run().items():
        print(cu, v)
