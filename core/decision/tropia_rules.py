"""قرار الحول الظاهر (FR-17، المرحلة 3): إحالة / سليم / غير حاسم من الانحراف ومقداره وعدم يقينه، بسبب مكتوب لكل قرار.

«إحالة» فقط إن تجاوز الانحراف العتبة **بوضوح خارج عدم اليقين** ويكون **أحادياً** (عين واحدة تحمل أغلب الانحراف) أو عمودياً؛ الانحراف الأفقي المتماثل
قد يكون نظراً إلى هدف أبعد من العدسة فيُعاد «غير حاسم» مع طلب إعادة التصوير بهدف على العدسة أو فحص التغطية. «سليم» فقط إن كان الانحراف
الأفقي والعمودي دون العتبة بوضوح. العتبات في configs/decision_v1.yaml (مسودة غير مجمّدة).
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

from core.modules.tropia import Deviation

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["tropia"]}


PD_PER_DEG = 100.0 * math.tan(math.radians(1.0))


def decide_tropia(dev: Deviation | None, cfg: dict | None = None) -> dict:
    """ADR-26: الانحراف الأفقي بين العينين H بعد طرح 2κ̄ (زاوية كابا المتوقعة)، وعدم يقين يضم القياس وتفاوت كابا (2κ) وتفاوت معامل هيرشبرغ؛ بلا شرط «حصة العين»
    لأن H لا يتأثر بانزياح التثبيت المشترك بينما الحصة تتأثر به (docs/tropia_nuisance_analysis.md). النمط المتماثل يُكتب تنبيهاً: قد يكون نظراً أبعد من العدسة."""
    cfg = cfg or load_cfg()
    thr, frac = cfg["refer_pd"], cfg["unilateral_min_fraction"]
    k_pd = cfg.get("kappa_prior_deg", 0.0) * PD_PER_DEG
    sd_k = cfg.get("kappa_sd_deg", 0.0) * PD_PER_DEG
    rsd = cfg.get("hirschberg_rel_sd", 0.0)
    out = {"module": "tropia", "unit": "prism_diopter", "versions": {"decision": cfg["version"], "status": cfg["status"]}}
    if dev is None:
        return {**out, "value": None, "direction": None, "decision": "inconclusive", "reasons": ["a measurement for each eye is required"]}
    h_raw, v = dev.horizontal_pd, dev.vertical_pd
    h = h_raw - 2.0 * k_pd
    hu = math.sqrt(dev.h_u_pd ** 2 + (2.0 * sd_k) ** 2 + (rsd * abs(h_raw)) ** 2)
    vu = math.hypot(dev.v_u_pd, rsd * abs(v))
    eye = dev.deviating_eye if dev.carry >= frac else None
    out.update(horizontal_pd=round(h, 2), horizontal_raw_pd=round(h_raw, 2), vertical_pd=round(v, 2), h_u_pd=round(hu, 2), v_u_pd=round(vu, 2), carry=round(dev.carry, 2),
               deviating_eye=eye, kappa_correction_pd=round(2.0 * k_pd, 2))
    big = abs(h) >= abs(v)
    out["value"] = round(h if big else v, 2)
    out["direction"] = ("exo" if h > 0 else "eso") if big else ("hyper_OD" if v > 0 else "hyper_OS")
    reasons, decision = [], None
    if abs(v) - vu >= thr:
        decision = "refer"
        reasons.append(f"vertical deviation {abs(v):.1f} PD (-u {vu:.1f}) >= {thr} PD ({'OD' if v > 0 else 'OS'} higher) (decision.tropia.refer_pd)")
    if abs(h) - hu >= thr:
        decision = "refer"
        reasons.append(f"horizontal {('exo' if h > 0 else 'eso')} deviation {abs(h):.1f} PD after kappa correction {2 * k_pd:.1f} (-u {hu:.1f}) >= {thr} PD (decision.tropia.refer_pd)")
        if eye is None:
            reasons.append("symmetric pattern between the eyes: may reflect fixation farther or nearer than the lens; retake looking straight at the lens")
    if decision is None:
        if abs(h) + hu >= thr or abs(v) + vu >= thr:
            decision = "inconclusive"
            reasons.append(f"deviation near the {thr} PD threshold (H {h:.1f}±{hu:.1f}, V {v:.1f}±{vu:.1f})")
        else:
            decision = "normal"
            reasons.append(f"horizontal {abs(h):.1f}±{hu:.1f} PD (after kappa correction) and vertical {abs(v):.1f}±{vu:.1f} PD are below {thr} PD (assumes fixation on the lens target)")
    out["decision"], out["reasons"] = decision, reasons
    return out
