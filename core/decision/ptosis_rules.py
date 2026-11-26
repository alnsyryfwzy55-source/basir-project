"""قرار التدلي من العينين معاً (FR-17): مطلق (MRD1 منخفض) ونسبي (عدم تماثل بين العينين)، بسبب مكتوب لكل قرار.

العين الأخرى ضابط داخلي: الأخطاء المشتركة (المقياس، ميلان الكاميرا، تقدير القزحية) تتلاشى في الفرق (روح ADR-08). والتدلي الثنائي لا يظهر في
الفرق فيلزم الحدّ المطلق أيضاً. العتبات من `configs/decision_v1.yaml` (مسودة غير مجمّدة، قاعدة 14)؛ والحكم بحد عدم اليقين لا بالقيمة المتوسطة
(قاعدة 5): «إحالة» فقط إن كان التجاوز واضحاً خارج عدم اليقين، و«سليم» فقط إن كان السلامة واضحة في **المعيارين** وفي **العينين**، وإلا «غير حاسم»
(قاعدة 16). عين واحدة لا تكفي لـ«سليم» أبداً.
"""
from __future__ import annotations

import math
from pathlib import Path

import yaml

from core.modules.ptosis import LidMeasurement

_CFG = Path(__file__).resolve().parents[2] / "configs" / "decision_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    d = yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))
    return {"version": d["version"], "status": d["status"], **d["ptosis"]}


def _u_mrd(mrd_mm: float, ppm: float, cfg: dict, proxy: bool = False) -> float:
    u = math.hypot(cfg["edge_sigma_px"] / ppm, cfg["scale_rel_sigma"] * abs(mrd_mm))
    return math.hypot(u, cfg["proxy_extra_sigma_mm"]) if proxy else u


def decide_ptosis(od: LidMeasurement | None, os_: LidMeasurement | None, ppm: float, cfg: dict | None = None) -> dict:
    """od = العين اليمنى للمريض (يسار الصورة)، os_ = اليسرى. ppm: مقياس مشترك للعينين (كاميرا ومسافة واحدتان)."""
    if ppm <= 0:
        raise ValueError("ppm must be positive")
    cfg = cfg or load_cfg()
    ok = {k: m for k, m in (("OD", od), ("OS", os_)) if m is not None and m.ok}
    out = {"module": "ptosis", "unit": "mm", "versions": {"decision": cfg["version"], "status": cfg["status"]}, "eyes_used": sorted(ok)}
    mrd = {k: m.mrd1_px / ppm for k, m in ok.items()}                    # بكسل ÷ مقياس مشترك
    u = {k: _u_mrd(v, ppm, cfg, ok[k].proxy) for k, v in mrd.items()}
    if cfg.get("abs_sd_mm") is not None:                                  # ADR-27: عدم يقين تجريبي (E2) بدل سيغما البكسل وحدها
        u = {k: math.hypot(cfg["abs_sd_mm"], cfg["scale_rel_sigma"] * abs(mrd[k]), cfg["proxy_extra_sigma_mm"] if ok[k].proxy else 0.0) for k in mrd}
    proxied = sorted(k for k in ok if ok[k].proxy)
    if proxied:
        out["proxy_eyes"] = proxied
    out["mrd1_mm"] = {k: round(v, 3) for k, v in mrd.items()}
    out["mrd1_u_mm"] = {k: round(v, 3) for k, v in u.items()}
    thr, asym_thr = cfg["mrd1_refer_mm"], cfg["asymmetry_refer_mm"]
    reasons, refer, clear = [], False, True
    for k in ok:                                                          # المعيار المطلق لكل عين
        if mrd[k] + u[k] <= thr:
            refer = True
            reasons.append(f"{k}: MRD1 {mrd[k]:.2f} mm (+u {u[k]:.2f}){' [from limbus center]' if ok[k].proxy else ''} <= {thr} mm (decision.ptosis.mrd1_refer_mm)")
        elif ok[k].proxy:
            clear = False                                                 # بديل بلا لمعة: لا «سليم» منه أبداً
            reasons.append(f"{k}: MRD1 estimated from the limbus center (no corneal reflex): {mrd[k]:.2f} mm (u {u[k]:.2f}); cannot support 'normal'")
        elif mrd[k] - u[k] <= thr:
            clear = False
            reasons.append(f"{k}: MRD1 {mrd[k]:.2f} mm near the {thr} mm threshold (within uncertainty {u[k]:.2f})")
    if len(ok) == 2:                                                      # المعيار النسبي: الأخطاء المشتركة تتلاشى
        asym = abs(mrd["OD"] - mrd["OS"])
        ua = math.hypot(math.sqrt(2) * cfg["edge_sigma_px"] / ppm, cfg["scale_rel_sigma"] * asym)
        if cfg.get("asym_sd_mm") is not None:
            ua = math.hypot(cfg["asym_sd_mm"], cfg["scale_rel_sigma"] * asym)
        if proxied:
            ua = math.hypot(ua, cfg["proxy_extra_sigma_mm"])
        out["asymmetry_mm"], out["asymmetry_u_mm"] = round(asym, 3), round(ua, 3)
        if asym - ua >= asym_thr:
            refer = True
            reasons.append(f"asymmetry {asym:.2f} mm (-u {ua:.2f}) >= {asym_thr} mm (decision.ptosis.asymmetry_refer_mm)")
        elif asym + ua >= asym_thr:
            clear = False
            reasons.append(f"asymmetry {asym:.2f} mm near the {asym_thr} mm threshold (within uncertainty {ua:.2f})")
    missing = [k for k in ("OD", "OS") if k not in ok]
    if refer:
        out["decision"] = "refer"
    elif missing or not clear:
        out["decision"] = "inconclusive"
        if missing:
            reasons.append(f"eye(s) not measurable: {','.join(missing)} (a single eye never yields 'normal')")
    else:
        out["decision"] = "normal"
        reasons.append("both eyes: MRD1 above threshold and asymmetry below threshold, outside the uncertainty")
    out["reasons"] = reasons
    return out


_SEVERE = Path(__file__).resolve().parents[2] / "configs" / "severe_lid_v1.yaml"


def decide_one_eye_closed(vis_od: float | None, vis_os: float | None, blink_od: bool, blink_os: bool, cfg: dict | None = None) -> dict | None:
    """عين شبه مغلقة (قزحيتها المرئية دون حد الرمش) والأخرى مفتوحة بوضوح: إحالة «تدلٍ شديد». لا يصدر قرار إن أُغلقت العينان معاً (رمشة) أو تعذّر القياس."""
    c = (cfg or yaml.safe_load(_SEVERE.read_text(encoding="utf-8")))["one_eye_closed"]
    if vis_od is None or vis_os is None or blink_od == blink_os:
        return None
    closed, other = ("OD", vis_os) if blink_od else ("OS", vis_od)
    if other < c["other_eye_min_visible_fraction"]:
        return None
    return {"module": "ptosis", "decision": "refer", "eye": closed, "other_visible_fraction": round(float(other), 2),
            "reasons": [f"one eye ({closed}) nearly closed while the other is open: severe ptosis not measurable in mm (decision.severe_lid)"],
            "versions": {"decision": "severe_lid_v1", "status": "DRAFT_NOT_FROZEN"}}
