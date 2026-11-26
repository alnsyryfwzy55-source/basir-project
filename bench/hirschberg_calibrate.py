"""معايرة هيرشبرغ **اصطناعية** لكل عين (OD عند x=-31 ملم، OS عند +31): تكتب configs/calibration_synthetic_v1.yaml.

    python -m bench.hirschberg_calibrate [--check]

الخط: عين تنظر إلى الكاميرا ثم تدور بزوايا معروفة (محور x ثم y) ← المتجه المقيس ← تطابق فردي ثلاثي. `--check` يقارن الملف المخزن بإعادة الحساب
(حتمي). النموذج الاصطناعي بلا انكسار قرني ولا جفن: الرقم **لا** معايرة سريرية، والمعامل الحقيقي يُعايَر على النموذج الميكانيكي (المرحلة 3).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import yaml

from bench.rotation_calibration import measure_vector_mm
from core.geometry.hirschberg import fit_2d, fit_axis
from synthetic.eye_model import EyeModel

OUT = Path(__file__).resolve().parents[1] / "configs" / "calibration_synthetic_v1.yaml"
OUT_2D = Path(__file__).resolve().parents[1] / "configs" / "calibration_synthetic_2d_v1.yaml"
GRID_2D_PD = np.arange(-50, 51, 10.0)
IPD_HALF_MM = 31.0
GRID_PD = np.arange(-40, 41, 4.0)


def eye_model(eye_x_mm: float) -> EyeModel:
    b = EyeModel()
    return EyeModel(eye_x_mm=eye_x_mm, center_px=(b.center_px[0] - b.px_per_mm * eye_x_mm, b.center_px[1]))


def fixation_yaw_deg(m: EyeModel) -> float:
    return float(-np.degrees(np.arctan(m.eye_x_mm / m.distance_mm)))


def calibrate_eye(eye_x_mm: float) -> dict:
    m = eye_model(eye_x_mm)
    yaw0 = fixation_yaw_deg(m)
    deg = np.degrees(np.arctan(GRID_PD / 100.0))
    vx = np.array([measure_vector_mm(m, yaw0 + d, 0.0, seed=i)[0] for i, d in enumerate(deg)])
    vy = np.array([measure_vector_mm(m, yaw0, d, seed=100 + i)[1] for i, d in enumerate(deg)])
    ax, ay = fit_axis(vx, GRID_PD), fit_axis(vy, GRID_PD)
    return {"x": {"a1": round(ax.a1, 4), "a3": round(ax.a3, 4)}, "y": {"a1": round(ay.a1, 4), "a3": round(ay.a3, 4)}}


def calibrate_eye_2d(eye_x_mm: float):
    """شبكة (x,y) من -50 إلى +50 درجة منشور (≈ ±27°) بخطوة 10: متجه ← دوران ثنائي البعد (لاتجاهات النظر التسعة)."""
    m = eye_model(eye_x_mm); yaw0 = fixation_yaw_deg(m)
    X, Y = np.meshgrid(GRID_2D_PD, GRID_2D_PD)
    rx, ry = X.ravel(), Y.ravel()
    vs = np.array([measure_vector_mm(m, yaw0 + np.degrees(np.arctan(a / 100.0)), np.degrees(np.arctan(b / 100.0)), seed=i)
                   for i, (a, b) in enumerate(zip(rx, ry))])
    return fit_2d(vs[:, 0], vs[:, 1], rx, ry)


def build_2d() -> dict:
    eyes = {}
    for name, x in (("OD", -IPD_HALF_MM), ("OS", +IPD_HALF_MM)):
        c = calibrate_eye_2d(x)
        eyes[name] = {"cx": [round(v, 5) for v in c.cx], "cy": [round(v, 5) for v in c.cy]}
    return {"version": "calibration_synthetic_2d_v1", "source": "synthetic_eye_model_NOT_CLINICAL", "status": "DRAFT_SYNTHETIC",
            "note": "rot_x,rot_y بدرجات المنشور = [vx,vy,vx^3,vx^2*vy,vx*vy^2,vy^3] · المعاملات؛ x نحو يمين الصورة، y لأسفل؛ الصفر = النظر إلى الكاميرا", "eyes": eyes}


def build() -> dict:
    return {"version": "calibration_synthetic_v1", "source": "synthetic_eye_model_NOT_CLINICAL", "status": "DRAFT_SYNTHETIC",
            "note": "PD = a1*v_mm + a3*v_mm^3 لكل محور؛ x موجب نحو يمين الصورة، y موجب لأسفل؛ العين تنظر إلى الكاميرا عند الصفر",
            "eyes": {"OD": calibrate_eye(-IPD_HALF_MM), "OS": calibrate_eye(+IPD_HALF_MM)}}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true"); ap.add_argument("--2d", dest="two_d", action="store_true"); a = ap.parse_args()
    out, d = (OUT_2D, build_2d()) if a.two_d else (OUT, build())
    if a.check:
        old = yaml.safe_load(out.read_text(encoding="utf-8"))
        sys.exit(0 if old == d else "stored calibration differs from recomputation")
    out.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
