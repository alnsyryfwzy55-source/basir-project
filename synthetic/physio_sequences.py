"""تسلسلات اصطناعية للحدقة والرأرأة ونقطة التقارب (المرحلة 6) بحقيقة مرجعية. اصطناعي: ليس بشراً حقيقيين، وديناميكا الحدقة مبسطة.

الحدقة: قطر لكل عين (ملم) مع استجابة للضوء (كمون ثم انقباض أسي ثم اتساع بعد الإطفاء) وضجيج ورمش. الرأرأة: دوران مترافق للعينين بدرجات المنشور (جيبية أو سن منشار)
مع انجراف بطيء وضجيج يعادل بكسل واحداً بعد تحويل هيرشبرغ (≈ 19 درجة منشور لكل ملم). نقطة التقارب: هدف يقترب بسرعة ثابتة، وتنكسر إحدى العينين عند مسافة معروفة.
"""
from __future__ import annotations

import numpy as np

from core.modules.npc import expected_nasal_pd

PD_PER_PX_AT_20PPM = 19.0 / 20.0


def pupil_sequence(d_od: float = 4.0, d_os: float = 4.0, fps: float = 60.0, dur_s: float = 20.0, light_on=(3.0, 9.0, 15.0), light_s: float = 3.0,
                   constriction=(0.30, 0.30), latency_s: float = 0.25, tau_s: float = 0.4, noise_mm: float = 0.05, blinks: int = 4, seed: int = 0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(dur_s * fps)) / fps
    out = {}
    for eye, d0, c in (("OD", d_od, constriction[0]), ("OS", d_os, constriction[1])):
        d = np.full_like(t, d0)
        for on in light_on:
            m = (t >= on + latency_s) & (t < on + light_s)
            d[m] = d0 * (1 - c * (1 - np.exp(-(t[m] - on - latency_s) / tau_s)))
            off = t >= on + light_s
            lowest = d0 * (1 - c * (1 - np.exp(-(light_s - latency_s) / tau_s)))
            d[off & (t < on + light_s + 3.0)] = d0 - (d0 - lowest) * np.exp(-(t[off & (t < on + light_s + 3.0)] - on - light_s) / 1.0)
        out[eye] = d + rng.normal(0, noise_mm, len(t))
    for _ in range(blinks):
        i = int(rng.integers(0, len(t) - 12))
        for e in out:
            out[e][i:i + 9] = np.nan
    return {"t_s": t, "OD": out["OD"], "OS": out["OS"], "light_on_s": list(light_on), "fps": fps}


def nystagmus_sequence(freq_hz: float = 0.0, amp_pd: float = 0.0, axis: str = "horizontal", waveform: str = "pendular", fps: float = 60.0, dur_s: float = 10.0,
                       noise_px: float = 1.0, drift_pd: float = 3.0, blinks: int = 3, nan_fraction: float = 0.0, seed: int = 0):
    rng = np.random.default_rng(seed)
    n = int(dur_s * fps); t = np.arange(n) / fps
    ph = 2 * np.pi * freq_hz * t
    wave = np.sin(ph) if waveform == "pendular" else 2.0 * ((freq_hz * t) % 1.0) - 1.0          # سن منشار: طور بطيء ثم عودة سريعة
    sig = 0.5 * amp_pd * wave if freq_hz > 0 else np.zeros(n)
    drift = drift_pd * np.sin(2 * np.pi * 0.15 * t + 1.0)
    rot = {}
    for eye in ("OD", "OS"):
        r = np.zeros((n, 2)); k = 0 if axis == "horizontal" else 1
        r[:, k] = sig + drift
        rot[eye] = r + rng.normal(0, noise_px * PD_PER_PX_AT_20PPM, r.shape)
    for _ in range(blinks):
        i = int(rng.integers(0, n - 12))
        for e in rot:
            rot[e][i:i + 9] = np.nan
    if nan_fraction > 0:
        for e in rot:
            rot[e][rng.random(n) < nan_fraction] = np.nan
    return {"t_s": t, "rot": rot, "fps": fps}


def npc_sequence(break_mm: float | None, deviating_eye: str = "OD", start_mm: float = 400.0, speed_mm_s: float = 40.0, ipd_half_mm: float = 31.0,
                 camera_mm: float = 400.0, fps: float = 60.0, noise_px: float = 1.0, deficit_pd: float = 18.0, seed: int = 0):
    rng = np.random.default_rng(seed)
    dur = (start_mm - 40.0) / speed_mm_s
    t = np.arange(int(dur * fps)) / fps
    d = start_mm - speed_mm_s * t
    exp = expected_nasal_pd(d, ipd_half_mm, camera_mm)
    n = {e: exp.copy() for e in ("OD", "OS")}
    if break_mm is not None:
        i0 = int(np.argmax(d <= break_mm))
        ramp = np.clip((np.arange(len(t)) - i0) / (0.2 * fps), 0, 1) * deficit_pd
        ramp[:i0] = 0
        n[deviating_eye] = exp - ramp
    for e in n:
        n[e] = n[e] + rng.normal(0, noise_px * PD_PER_PX_AT_20PPM, len(t))
    return {"t_s": t, "nasal": n, "start_mm": start_mm, "speed_mm_s": speed_mm_s, "ipd_half_mm": ipd_half_mm, "camera_mm": camera_mm, "fps": fps}
