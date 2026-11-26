"""حساسية خط القياس الكلاسيكي لعيوب واقعية على صور اصطناعية بحقيقة مرجعية (المرحلة 1، ADR-18).

يقيس: خطأ مركز الحوف، وخطأ متجه (لمعة ← حوف) بدرجات المنشور (1 ملم ≈ 20 درجة)، ونسبة الرفض الصريح (MeasureError).
الرفض ليس خطأً: النظام يفضّل «غير حاسم» (قاعدة 16). أي خطأ كبير بلا رفض هو الخطر الحقيقي.
الاصطناعي رسم كرتوني: النتائج حد أدنى للخطأ الحقيقي لا تقدير له.

    python -m bench.robustness_synthetic [--n 30] [--out reports/stage1_robustness.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

from core.geometry.eye_target import MeasureError, glint_to_limbus_vector, locate_iris
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, render

PD_PER_MM = 20.0


def cell(m: EyeModel, lids: Lids | None, n: int, seed: int = 0, noise: float = 2.0, blur: float = 0.8, constrained: bool = True) -> dict:
    rng = np.random.default_rng(seed)
    lim_err, vec_pd, fail, silent = [], [], 0, 0
    for i in range(n):
        yaw, pitch = rng.uniform(-10, 10, 2)                     # حتى نحو 17 درجة منشور
        img, (L, P) = render(m, yaw, pitch, lids=lids, noise_sigma=noise, blur_sigma=blur, rng=rng)
        try:
            c, r = locate_iris(img)
            v, lim, g = glint_to_limbus_vector(img, c, r, expected_limbus_radius_px=(R_LIMBUS * m.px_per_mm if constrained else None))
        except MeasureError:
            fail += 1
            continue
        lim_err.append(float(np.hypot(lim.center[0] - L[0], lim.center[1] - L[1])))
        true_v = (np.array(P) - np.array(L)) / m.px_per_mm
        e_pd = float(np.hypot(*(np.array(v) / m.px_per_mm - true_v)) * PD_PER_MM)
        vec_pd.append(e_pd)
    q = lambda a, p: float(np.percentile(a, p)) if a else None
    return {"n": n, "refused": fail, "limbus_err_px": {"median": q(lim_err, 50), "p95": q(lim_err, 95), "max": max(lim_err) if lim_err else None},
            "vector_err_pd": {"median": q(vec_pd, 50), "p95": q(vec_pd, 95), "max": max(vec_pd) if vec_pd else None}}


GRID = [
    ("clean", EyeModel(), None),
    ("lid_upper_15", EyeModel(), Lids(cover_upper=0.15)),
    ("lid_upper_25", EyeModel(), Lids(cover_upper=0.25)),
    ("lid_upper_35", EyeModel(), Lids(cover_upper=0.35)),
    ("lid_up25_low10", EyeModel(), Lids(cover_upper=0.25, cover_lower=0.10)),
    ("lid_up25_lashes", EyeModel(), Lids(cover_upper=0.25, lashes=30)),
    ("pupil_x1.13", EyeModel(pupil_magnification=1.13), None),
    ("realistic_mix", EyeModel(pupil_magnification=1.13), Lids(cover_upper=0.2, cover_lower=0.08, lashes=30)),
]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--out", default="reports/stage1_robustness.json")
    a = ap.parse_args(argv)
    res = {name: cell(m, lids, a.n) for name, m, lids in GRID}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    for k, v in res.items():
        print(f"{k:18s} refused {v['refused']:2d}/{v['n']}  limbus px med/p95/max "
              f"{v['limbus_err_px']['median']:.2f}/{v['limbus_err_px']['p95']:.2f}/{v['limbus_err_px']['max']:.2f}  "
              f"vector PD med/p95/max {v['vector_err_pd']['median']:.2f}/{v['vector_err_pd']['p95']:.2f}/{v['vector_err_pd']['max']:.2f}"
              if v['limbus_err_px']['median'] is not None else f"{k}: all refused")
    return 0


if __name__ == "__main__":
    sys.exit(main())
