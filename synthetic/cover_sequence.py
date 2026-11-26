"""تسلسل فحص التغطية الاصطناعي بحقيقة مرجعية: ظهور كل عين ومتجه اللمعة − مركز الحوف (ملم) لكل إطار.

الحقيقة بالهندسة المضبوطة (core/geometry لا يُستدعى: `synthetic.eye_model.geometry`) بلا تصيير صور (سرعة)، مع ضجيج بكسل ورمش عشوائي قصير. الأنواع:
  normal: لا حركة. manifest (حول ظاهر): عند تغطية العين المثبِّتة تتحرك العين المنحرفة نحو التثبيت؛ latent (كامن): عند تغطية أي عين تنحرف خلف الغطاء،
  وعند الكشف تعود بحركة تُرى. الانحراف d بدرجات المنشور: سالب = نحو الصدغ (exo)، موجب = نحو الأنف (eso). اصطناعي: ليس بشراً حقيقيين.
"""
from __future__ import annotations

import numpy as np

from bench.hirschberg_calibrate import eye_model, fixation_yaw_deg
from synthetic.eye_model import geometry

IPD_HALF = 31.0


def _vec_mm(eye: str, nasal_pd: float, up_pd: float) -> np.ndarray:
    m = eye_model(-IPD_HALF if eye == "OD" else +IPD_HALF)
    yaw0 = fixation_yaw_deg(m)
    dy = np.degrees(np.arctan(nasal_pd / 100.0)) * (1 if eye == "OD" else -1)         # أنف OD = +x، وأنف OS = −x
    dp = -np.degrees(np.arctan(up_pd / 100.0))
    L, P = geometry(m, yaw0 + dy, dp)[:2]
    return (np.array(P) - np.array(L)) / m.px_per_mm


def _smooth(t, t0, dur):
    return float(np.clip((t - t0) / dur, 0.0, 1.0))


def simulate(kind: str = "normal", deviating_eye: str = "OD", d_nasal_pd: float = 0.0, d_up_pd: float = 0.0, fps: float = 60.0,
             cycles: int = 3, noise_px: float = 1.0, blinks: int = 4, seed: int = 0, cover_s: float = 3.0, latency_s: float = 0.15, move_s: float = 0.12):
    """يرجع dict: vec_mm[eye] (n,2) مع NaN للمغطاة، visible[eye]، truth_events (قائمة (eye,t_on,t_off))."""
    rng = np.random.default_rng(seed)
    t_end = 2.0 + 2 * cycles * 2 * cover_s + 1.0
    n = int(t_end * fps); t = np.arange(n) / fps
    sched, cur = [], 2.0
    for eye in ("OD", "OS"):
        for _ in range(cycles):
            sched.append((eye, cur, cur + cover_s)); cur += 2 * cover_s              # 3 ث مغطاة ثم 3 ث مكشوفة
    visible = {e: np.ones(n, bool) for e in ("OD", "OS")}
    for eye, a, b in sched:
        visible[eye][(t >= a) & (t < b)] = False
    for _ in range(blinks):                                                           # رمش قصير للعينين معاً (لا يُعدّ غطاءً)
        i = int(rng.integers(0, n - 20)); visible["OD"][i:i + 9] = False; visible["OS"][i:i + 9] = False
    other = {"OD": "OS", "OS": "OD"}
    vec = {e: np.full((n, 2), np.nan) for e in ("OD", "OS")}
    cache: dict = {}
    for i, ti in enumerate(t):
        pos = {e: (0.0, 0.0) for e in ("OD", "OS")}
        d = (d_nasal_pd, d_up_pd)
        cov = next(((e, a, b) for e, a, b in sched if a <= ti < b), None)
        last = next(((e, a, b) for e, a, b in reversed(sched) if ti >= b and ti - b < 2.5), None)
        if kind == "manifest":
            F, D = other[deviating_eye], deviating_eye              # العين المثبِّتة F والمنحرفة D
            dev = (1.0, 1.0)                                         # D منحرفة افتراضياً
            if cov and cov[0] == F:                                  # تغطية F: D تأخذ التثبيت بعد زمن كمون
                w = _smooth(ti, cov[1] + latency_s, move_s); dev = (1 - w, 1 - w)
            elif last and last[0] == F:                              # كشف F: D تعود للانحراف
                w = _smooth(ti, last[2] + latency_s, move_s); dev = (w, w)
            pos[D] = (d[0] * dev[0], d[1] * dev[1])
        elif kind == "latent":
            for e in ("OD", "OS"):
                dd = 0.0
                if cov and cov[0] == e:
                    dd = _smooth(ti, cov[1] + 0.05, 0.5)             # تنحرف ببطء خلف الغطاء
                elif last and last[0] == e:
                    dd = 1 - _smooth(ti, last[2] + latency_s, move_s)  # تعود للتثبيت بعد الكشف
                pos[e] = (d[0] * dd, d[1] * dd)
        for e in ("OD", "OS"):
            key = (e, round(pos[e][0], 3), round(pos[e][1], 3))
            if key not in cache:
                cache[key] = _vec_mm(e, *pos[e])
            vec[e][i] = cache[key]
    ppm = eye_model(-IPD_HALF).px_per_mm
    for e in vec:
        vec[e] = vec[e] + rng.normal(0, noise_px / ppm, vec[e].shape)
        vec[e][~visible[e]] = np.nan
    return {"vec_mm": vec, "visible": visible, "fps": fps, "truth_events": sched, "px_per_mm": ppm}
