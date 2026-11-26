"""الرأرأة (FR-16): تردد وسعة واتجاه ونوع الموجة من حركة العينين المترافقة، مع قرار عند وجودها.

الإشارة: متوسط دوران العينين (إشارة «النسخة» version) بدرجات المنشور لكل محور؛ الرأرأة غالباً مترافقة فتبقى في المتوسط وتتلاشى حركة الكاميرا/الرأس المشتركة
لأن المتجه (اللمعة − مركز الحوف) نسبي. تُزال الانجرافات البطيئة بوسيط متحرك ثانية واحدة، ثم طيف دوري (نافذة هان): قمة في النطاق، ونسبة القمة إلى وسيط
طيف النطاق، والسعة (المئين 5 إلى 95 للإشارة المصفّاة) بالدرجة، وعدد الدورات في النافذة. موجودة إن اجتمعت السعة والنسبة والدورات؛ وإلا غائبة بوضوح أو غير حاسمة
(إطارات صالحة قليلة). النوع: «jerk» (سن منشار، مقياس انحراف السرعة) أو «pendular». السعة = سعة المركّبة الطيفية السائدة (لا مدى الضجيج الواسع: الضجيج الأبيض وحده يعطي مدى > 1 درجة). لا تشخيص سبب.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["nystagmus"]}


def _highpass(x: np.ndarray, fps: float) -> np.ndarray:
    k = int(round(fps)) | 1
    pad = np.pad(x, k // 2, mode="edge")
    med = np.array([np.median(pad[i:i + k]) for i in range(len(x))])
    return x - med


def _axis(sig: np.ndarray, fps: float, cfg: dict) -> dict:
    ok = ~np.isnan(sig)
    if len(sig) < 2 * fps:                                                         # نافذة أقصر من ثانيتين: لا طيف يُعتدّ به
        return {"ok": False, "reason": f"window of {len(sig)} frames is shorter than 2 s"}
    if ok.mean() < cfg["min_valid_fraction"]:
        return {"ok": False, "reason": f"valid frames {ok.mean():.2f} < {cfg['min_valid_fraction']}"}
    x = np.interp(np.arange(len(sig)), np.flatnonzero(ok), sig[ok])               # سد فجوات الرمش القصيرة بالاستيفاء
    x = _highpass(x, fps)
    n = len(x)
    w = np.hanning(n)
    spec = np.abs(np.fft.rfft((x - x.mean()) * w)) ** 2
    f = np.fft.rfftfreq(n, 1 / fps)
    lo, hi = cfg["band_hz"]
    band = (f >= lo) & (f <= hi)
    if band.sum() < 3:
        return {"ok": False, "reason": "window too short for the frequency band"}
    k = int(np.argmax(np.where(band, spec, -1)))
    noise = float(np.median(spec[band])) or 1e-12
    snr = float(spec[k] / noise)
    pp_pd = float(4.0 * np.sqrt(spec[k]) / w.sum())                                # سعة المركّبة السائدة (قمة إلى قمة) من طيفها، لا مدى الضجيج الكلي
    band_power = float(spec[band].sum()) or 1e-12
    purity = float(spec[band & (np.abs(f - f[k]) <= 0.4)].sum() / band_power)     # حصة الطاقة قرب القمة: الضجيج الأبيض موزّع، والرأرأة مركّزة
    amp_deg = math.degrees(math.atan(pp_pd / 100.0))
    v = np.gradient(x) * fps
    sk = float(((v - v.mean()) ** 3).mean() / (v.std() ** 3 + 1e-12))
    return {"ok": True, "freq_hz": float(f[k]), "snr": snr, "amplitude_pd": pp_pd, "amplitude_deg": amp_deg,
            "purity": purity, "cycles": float(f[k] * n / fps), "waveform": "jerk" if abs(sk) > 0.7 else "pendular", "velocity_skew": sk}


def analyze_nystagmus(rot_od_pd, rot_os_pd, fps: float, cfg: dict | None = None) -> dict:
    """rot_*: مصفوفة [n,2] (x يمين الصورة، y لأسفل) بدرجات المنشور مع NaN للإطارات غير الصالحة. يرجع قراراً وصفياً."""
    cfg = cfg or load_cfg()
    a, b = np.asarray(rot_od_pd, float), np.asarray(rot_os_pd, float)
    if a.shape != b.shape or a.ndim != 2 or a.shape[1] != 2:
        raise ValueError("rotation series must be [n,2] arrays of the same length")
    if fps <= 0:
        raise ValueError("fps must be positive")
    ver = np.nanmean(np.stack([a, b]), 0)                                          # نسخة العينين (x ثم y)
    ver[np.isnan(a).any(1) | np.isnan(b).any(1)] = np.nan
    axes = {"horizontal": _axis(ver[:, 0], fps, cfg), "vertical": _axis(ver[:, 1], fps, cfg)}
    out = {"module": "nystagmus", "unit": "degree", "versions": {"decision": cfg["version"], "status": cfg["status"]}, "axes": axes}
    usable = [k for k, v in axes.items() if v["ok"]]
    if not usable:
        return {**out, "value": None, "decision": "inconclusive", "reasons": [f"{k}: {v['reason']}" for k, v in axes.items()]}
    present = [k for k in usable if axes[k]["amplitude_deg"] >= cfg["min_amplitude_deg"] and axes[k]["snr"] >= cfg["min_snr"] and axes[k]["purity"] >= cfg["min_purity"] and axes[k]["cycles"] >= cfg["min_cycles"]]
    if present:
        k = max(present, key=lambda z: axes[z]["amplitude_deg"])
        v = axes[k]
        out.update(value=round(v["amplitude_deg"], 2), frequency_hz=round(v["freq_hz"], 2), direction=k, waveform=v["waveform"], decision="refer",
                   reasons=[f"rhythmic {k} eye oscillation {v['freq_hz']:.1f} Hz, amplitude {v['amplitude_deg']:.2f} deg (>= {cfg['min_amplitude_deg']}), SNR {v['snr']:.0f}, "
                            f"{v['cycles']:.0f} cycles, {v['waveform']} (decision.nystagmus.*)"])
    elif len(usable) == 2 and all(axes[k]["snr"] < cfg["min_snr"] or axes[k]["purity"] < cfg["min_purity"] or axes[k]["amplitude_deg"] < cfg["min_amplitude_deg"] for k in usable):
        out.update(value=0.0, decision="normal", reasons=["no rhythmic oscillation above the amplitude and spectral-peak thresholds in either axis"])
    else:
        out.update(value=None, decision="inconclusive", reasons=["only one axis analyzable and it shows no nystagmus"])
    return out
