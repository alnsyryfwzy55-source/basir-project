"""أثر عوامل «الإزعاج» الفيزيولوجية على قرار الحول الظاهر من صورة واحدة (المرحلة 3، اصطناعي، ADR-26). الغرض: كم إنذاراً كاذباً وكم حول يفوته القرار الحالي، ولماذا.

العوامل (كلها غير حول): (1) زاوية كابا، نحو 5° ± 1.4° في دراسة 977 بالغاً (إيران) و2 إلى 3.4° في دراسات أخرى؛ موجبة في العينين تُظهر انعكاساً أنفياً فتبدو العينان «خارجيتين».
فرق كابا بين العينين لم أجد له قيماً منشورة (الأرجح صغير)، فيُمسح كسيناريو. (2) معامل هيرشبرغ الفردي: 12 إلى 28 درجة/ملم بين الناس (SD نحو 10% إلى 30% من المتوسط). (3) خطأ التثبيت: انزياح بصري مشترك
للعينين (v) أو تقاربي متماثل (c). (4) ضجيج الانعكاس والحوف.
الإشارات (كالنواة): rx موجب نحو يمين الصورة؛ H = rx(OS) − rx(OD) موجب = خارجي. كابا موجب k يُزيح الانعكاس أنفياً أي يُدير العين «خارجياً» k: rx(OD) = −k، rx(OS) = +k فيدخل في H بـ k_od + k_os.
حول أحادي خارجي T في OS: rx(OS) += T؛ داخلي: −T. v يُضاف لكلتا العينين، وc: rx(OD) += c و rx(OS) −= c.

    python -m bench.tropia_nuisance [--n 4000]
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from core.decision.tropia_rules import decide_tropia, load_cfg
from core.geometry.hirschberg import load_calibration
from core.modules.tropia import measure_deviation

PD_PER_DEG = 100.0 * np.tan(np.radians(1.0))
PPM = 30.0
CAL = load_calibration()


def _vec(axis, pd):
    v = np.linspace(-3.0, 3.0, 6001)
    y = np.array([axis.pd(x) for x in v])
    o = np.argsort(y)
    return float(np.interp(pd, y[o], v[o]))


def population(n, rng, mu_kappa=3.5, sd_between=1.4, sd_inter=1.0, sd_ratio=0.2, sd_v=3.0, sd_c=2.0, noise_px=1.5, t_pd=0.0, t_dir=None, p_far=0.0, far_c_pd=-7.9):
    out = []
    for _ in range(n):
        kc = max(rng.normal(mu_kappa, sd_between), 0.0)
        k_od, k_os = max(kc + rng.normal(0, sd_inter / 2), 0), max(kc + rng.normal(0, sd_inter / 2), 0)
        f = max(rng.normal(1.0, sd_ratio), 0.3)                       # معامل هيرشبرغ الفردي النسبي (بيانات الشخص)
        v, c = rng.normal(0, sd_v), rng.normal(0, sd_c)
        if rng.random() < p_far:                                      # نظر بعيد بدل العدسة: كل عين تدور للخارج نحو 7.9 درجة منشور (IPD ÷ 40 سم)
            c += far_c_pd
        d = (t_dir if t_dir is not None else rng.choice([-1, 1])) * t_pd  # +: خارجي في OS
        rx_od = -k_od * PD_PER_DEG + v + c
        rx_os = k_os * PD_PER_DEG + v - c + d
        vx_od = _vec(CAL["OD"].x, rx_od) / f + rng.normal(0, noise_px / PPM)
        vx_os = _vec(CAL["OS"].x, rx_os) / f + rng.normal(0, noise_px / PPM)
        vy = rng.normal(0, noise_px / PPM, 2)
        out.append(((vx_od, vy[0]), (vx_os, vy[1])))
    return out


def decide_legacy(pop, cfg):
    """القاعدة السابقة على ADR-26 (حصة العين بلا طرح كابا) محفوظة للمقارنة وإعادة الإنتاج."""
    cnt = {"normal": 0, "refer": 0, "inconclusive": 0}
    thr, frac = cfg["refer_pd"], cfg["unilateral_min_fraction"]
    for od, os_ in pop:
        d = measure_deviation(od, os_, CAL["OD"], CAL["OS"], PPM, cfg["vector_sigma_px"], cfg["vector_sigma_px"])
        h, v, hu, vu = d.horizontal_pd, d.vertical_pd, d.h_u_pd, d.v_u_pd
        dec = None
        if abs(v) - vu >= thr:
            dec = "refer"
        if abs(h) - hu >= thr:
            dec = "refer" if d.carry >= frac else (dec or "inconclusive")
        if dec is None:
            dec = "inconclusive" if (abs(h) + hu >= thr or abs(v) + vu >= thr) else "normal"
        cnt[dec] += 1
    return {k: x / len(pop) for k, x in cnt.items()}


def decide_current(pop, cfg):
    """القاعدة المعتمدة اليوم (core.decision.tropia_rules بعد ADR-26)."""
    cnt = {"normal": 0, "refer": 0, "inconclusive": 0}
    for od, os_ in pop:
        dev = measure_deviation(od, os_, CAL["OD"], CAL["OS"], PPM, cfg["vector_sigma_px"], cfg["vector_sigma_px"])
        cnt[decide_tropia(dev, cfg)["decision"]] += 1
    return {k: v / len(pop) for k, v in cnt.items()}


def decide_kappa_corrected(pop, cfg, **_):
    return decide_current(pop, cfg)


def run(n=4000, seed=0):
    cfg = load_cfg()
    rng = np.random.default_rng(seed)
    out = {"assumptions": {"kappa_mean_deg": 3.5, "kappa_between_sd_deg": 1.4, "kappa_interocular_sd_deg_scenarios": [0.5, 1.0, 1.5], "hirschberg_ratio_rel_sd_scenarios": [0.1, 0.2, 0.3],
                           "fixation_version_sd_pd": [0, 3, 6], "fixation_convergence_sd_pd": [0, 2, 4], "thr_pd": cfg["refer_pd"]}}
    central = dict(mu_kappa=3.5, sd_inter=1.0, sd_ratio=0.2, sd_v=3.0, sd_c=2.0)
    normals = population(n, rng, **central)
    out["central_no_strabismus"] = {"legacy_rule": decide_legacy(normals, cfg), "current_rule_adr26": decide_current(normals, cfg)}
    sens = {}
    for t in (10, 15, 20, 30):
        pop = population(n // 2, rng, **central, t_pd=t)
        sens[str(t)] = {"legacy_rule": decide_legacy(pop, cfg), "current_rule_adr26": decide_current(pop, cfg)}
    out["central_unilateral_deviation"] = sens
    sweep = []
    for name, grid in (("mu_kappa", [2.0, 3.5, 5.0]), ("sd_inter", [0.5, 1.0, 1.5]), ("sd_ratio", [0.1, 0.2, 0.3]), ("sd_v", [0.0, 3.0, 6.0]), ("sd_c", [0.0, 2.0, 4.0])):
        for g in grid:
            kw = {**central, name: g}
            pop = population(n // 2, rng, **kw)
            sweep.append({"factor": name, "value": g, "legacy_refer": decide_legacy(pop, cfg)["refer"], "adr26_refer": decide_current(pop, cfg)["refer"]})
    out["false_refer_sweep"] = sweep
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=4000)
    r = run(ap.parse_args().n)
    print(json.dumps(r, indent=1))
