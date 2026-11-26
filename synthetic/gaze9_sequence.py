"""تسلسل اتجاهات النظر التسعة الاصطناعي بحقيقة مرجعية: متجه اللمعة − مركز الحوف (ملم) لكل إطار لكل عين، وخطوات بأوقات (كما يسجلها التطبيق).

العينان تثبّتان كل هدف بدقة هندسية (core.modules.gaze9.expected_rotation_pd) ثم يُضاف انحراف مفروض لـOD لكل اتجاه: h_exo_pd[اسم] (موجب = exo) وv_hyper_pd[اسم]
(موجب = OD أعلى). ساكاد 0.2 ث بين الأهداف، ضجيج بكسل، رمش عشوائي، وميلان رأس اختياري (يُدوَّر المتجه كما تراه الكاميرا). اصطناعي: ليس بشراً.
"""
from __future__ import annotations

import math

import numpy as np

from bench.hirschberg_calibrate import eye_model, fixation_yaw_deg
from core.modules.gaze9 import POSITIONS, expected_rotation_pd, load_cfg
from synthetic.eye_model import geometry

IPD_HALF = 31.0


def _vec_mm(eye: str, rot_x_pd: float, rot_y_pd: float) -> np.ndarray:
    m = eye_model(-IPD_HALF if eye == "OD" else +IPD_HALF)
    yaw = fixation_yaw_deg(m) + math.degrees(math.atan(rot_x_pd / 100.0))
    pitch = math.degrees(math.atan(rot_y_pd / 100.0))
    L, P = geometry(m, yaw, pitch)[:2]
    return (np.array(P) - np.array(L)) / m.px_per_mm


def simulate(h_exo_pd: dict | None = None, v_hyper_pd: dict | None = None, fps: float = 60.0, noise_px: float = 1.0, blinks: int = 3,
             roll_deg: float = 0.0, seed: int = 0, missing: tuple = ()):
    cfg = load_cfg(); h_exo_pd = h_exo_pd or {}; v_hyper_pd = v_hyper_pd or {}
    rng = np.random.default_rng(seed)
    hold = cfg["hold_s"]; n = int((len(POSITIONS) * hold + 1.0) * fps); t = np.arange(n) / fps
    steps = [{"name": nm, "t_start_s": i * hold, "t_end_s": (i + 1) * hold} for i, (nm, _, _) in enumerate(POSITIONS)]
    targets = {}
    for nm, gx, gy in POSITIONS:
        r = {}
        for eye, ex in (("OD", -IPD_HALF), ("OS", IPD_HALF)):
            r[eye] = list(expected_rotation_pd(ex, gx, gy, cfg))
        r["OD"][0] += -h_exo_pd.get(nm, 0.0); r["OD"][1] += -v_hyper_pd.get(nm, 0.0)    # exo ⇒ OD تدور نحو الصدغ (يسار الصورة)
        targets[nm] = r
    vec = {e: np.full((n, 2), np.nan) for e in ("OD", "OS")}
    cache = {}
    for i, ti in enumerate(t):
        k = min(int(ti // hold), len(POSITIONS) - 1)
        nm = POSITIONS[k][0]; prev = targets[POSITIONS[k - 1][0]] if k > 0 else targets[nm]
        w = float(np.clip((ti - k * hold) / 0.2, 0.0, 1.0)) if k > 0 else 1.0
        for e in ("OD", "OS"):
            rot = [prev[e][j] * (1 - w) + targets[nm][e][j] * w for j in range(2)]
            key = (e, round(rot[0], 2), round(rot[1], 2))
            if key not in cache:
                cache[key] = _vec_mm(e, *rot)
            vec[e][i] = cache[key]
    ppm = eye_model(-IPD_HALF).px_per_mm
    a = math.radians(roll_deg)
    for e in vec:
        v = vec[e] + rng.normal(0, noise_px / ppm, vec[e].shape)
        vec[e] = np.stack([v[:, 0] * math.cos(a) - v[:, 1] * math.sin(a), v[:, 0] * math.sin(a) + v[:, 1] * math.cos(a)], 1)   # الكاميرا ترى المتجه مدوَّراً مع الرأس
    for _ in range(blinks):
        i = int(rng.integers(0, n - 12))
        for e in vec:
            vec[e][i:i + 9] = np.nan
    for nm in missing:                                                         # اتجاه لم يُصوَّر (مثلاً العين خارج الإطار)
        s = next(x for x in steps if x["name"] == nm)
        for e in vec:
            vec[e][(t >= s["t_start_s"]) & (t < s["t_end_s"])] = np.nan
    return {"t_s": t, "vec_mm": vec, "steps": steps, "fps": fps, "px_per_mm": ppm}
