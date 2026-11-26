"""الحدقة (FR-16): تفاوت الحدقتين، والاستجابة للضوء (سعة الانقباض وكمونه) من سلسلة قطر زمنية.

القطر مقيس بالملم **ظاهراً عبر القرنية** (core/geometry/pupil) وبمقياس مشترك للعينين، فيتلاشى العامل المشترك في الفرق. تفاوت الحدقتين = وسيط |قطر OD − قطر OS|
عبر الإطارات الصالحة. القرار بالعتبة المسودة (1 ملم، configs/decision_v1.yaml) مع عدم يقين القياس؛ والاستجابة للضوء تُبلَّغ مقاييس وصفية بلا قرار (لا عتبة منشورة بعد).
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["pupil"]}


def anisocoria(d_od_mm, d_os_mm, px_per_mm: float, cfg: dict | None = None, min_frames: int = 1, mask=None) -> dict:
    """قياس مصحوب بقرار (يُحسب على إطارات الإضاءة الثابتة: mask = الإطارات قبل أي ضوء مضاف، فالانقباض يغيّر الفرق): «إحالة» إن تجاوز التفاوت العتبة بوضوح، «سليم» إن كان دونها بوضوح، وإلا «غير حاسم»."""
    cfg = cfg or load_cfg()
    if px_per_mm <= 0:
        raise ValueError("px_per_mm must be positive")
    a, b = np.asarray(d_od_mm, float), np.asarray(d_os_mm, float)
    if a.shape != b.shape:
        raise ValueError("diameter series must have the same length")
    ok = ~np.isnan(a) & ~np.isnan(b)
    if mask is not None:
        mask = np.asarray(mask, bool)
        if mask.shape != a.shape:
            raise ValueError("mask must have the same length as the series")
        ok &= mask
    out = {"module": "pupil", "unit": "mm", "versions": {"decision": cfg["version"], "status": cfg["status"]}, "n_frames_used": int(ok.sum())}
    if ok.sum() < min_frames:
        return {**out, "value": None, "decision": "inconclusive", "reasons": ["no frame with both pupils measured"]}
    diff = float(np.median(np.abs(a[ok] - b[ok])))
    signed = float(np.median(a[ok] - b[ok]))
    u = math.sqrt(2) * cfg["diameter_sigma_px"] / px_per_mm                         # عدم يقين الفرق بين قطرين (محافظ: بلا تقليل بالوسيط)
    thr = cfg["anisocoria_refer_mm"]
    out.update(value=round(diff, 3), signed_od_minus_os_mm=round(signed, 3), u_mm=round(u, 3), median_od_mm=round(float(np.median(a[ok])), 3),
               median_os_mm=round(float(np.median(b[ok])), 3), larger_pupil=("OD" if signed > 0 else "OS"))
    if diff - u >= thr:
        out["decision"], out["reasons"] = "refer", [f"pupil size difference {diff:.2f} mm (-u {u:.2f}) >= {thr} mm; larger: {out['larger_pupil']} (decision.pupil.anisocoria_refer_mm)"]
    elif diff + u < thr:
        out["decision"], out["reasons"] = "normal", [f"pupil size difference {diff:.2f}±{u:.2f} mm is below {thr} mm"]
    else:
        out["decision"], out["reasons"] = "inconclusive", [f"pupil size difference {diff:.2f}±{u:.2f} mm is near the {thr} mm threshold"]
    return out


def light_response(t_s, d_mm, light_on_s: float, fps: float, baseline=(1.0, 0.1), window_s: float = 3.0, onset_frac: float = 0.10) -> dict:
    """الاستجابة لتشغيل الضوء عند light_on_s: القاعدة (وسيط قبله)، أصغر قطر بعده (وسيط متحرك 0.1 ث)، السعة النسبية، الكمون إلى انقباض 10%، وزمن الذروة."""
    t, d = np.asarray(t_s, float), np.asarray(d_mm, float)
    pre = (t >= light_on_s - baseline[0]) & (t < light_on_s - baseline[1]) & ~np.isnan(d)
    post = (t >= light_on_s) & (t < light_on_s + window_s)
    if pre.sum() < 5 or (post & ~np.isnan(d)).sum() < 10:
        return {"ok": False, "reason": "too few valid frames around the light event"}
    base = float(np.median(d[pre]))
    k = max(int(round(0.1 * fps)), 1)
    seg, ts = d[post], t[post]
    sm = np.array([np.nanmedian(seg[max(i - k // 2, 0):i + k // 2 + 1]) for i in range(len(seg))])
    i_min = int(np.nanargmin(sm))
    amp = (base - float(sm[i_min])) / base
    below = np.where(sm <= base * (1 - onset_frac))[0]
    lat = float(ts[below[0]] - light_on_s) if len(below) else None
    return {"ok": True, "baseline_mm": base, "min_mm": float(sm[i_min]), "constriction_fraction": amp, "latency_s": lat, "time_to_min_s": float(ts[i_min] - light_on_s)}
