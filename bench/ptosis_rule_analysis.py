"""تحليل قاعدة قرار التدلي بمعاملات حقيقية من تقييم Periorbital (E2): أخطاء القياس وانحيازها حسب تغطية الجفن وفرق العينين الطبيعي (ADR-27، اصطناعي بمعاملات واقعية).

معاملات من reports/ptosis_e2_periorbital.md (أقنعة يدوية، صور CFD غالباً، بلا لمعة):
- MRD1 الطبيعي بتعريفنا: متوسط الشخص ≈ 3.2 ± 0.85 ملم، وفرق العينين الطبيعي SD ≈ 0.58 (وسيط |L−R| 0.40، المئين 90 = 0.91).
- خطأ القياس (المتنبَّأ − اليدوي): SD 0.38 للعين، وSD 0.36 لفرق العينين ⇒ مكوّن مشترك ≈ 0.28 وخاص بكل عين ≈ 0.255.
- انحياز الخطأ حسب MRD الحقيقي: (4.9، −0.33)، (3.5، −0.04)، (2.4، +0.24)، (1.46، +0.43) ملم؛ وأدنى من 1.46 غير معروف (n=3) فيُمسح كسيناريو (0.43 أو 0.9).
- مقياس القزحية السكاني: ±4% مشترك.
حالات التدلي: أحادي (العين المصابة بـ MRD1 في مجال شدة) وثنائي. المقارنة: القاعدة قبل ADR-27 مقابل القاعدة بعدم يقين تجريبي.

    python -m bench.ptosis_rule_analysis [--n 20000]
"""
from __future__ import annotations

import argparse
import json

import numpy as np

from core.decision.ptosis_rules import decide_ptosis, load_cfg
from core.modules.ptosis import LidMeasurement

PPM = 30.0
BIAS_PTS = [(0.0, None), (1.46, 0.43), (2.4, 0.24), (3.5, -0.04), (4.9, -0.33), (8.0, -0.33)]


def bias_at(m, low):
    xs = [0.0, 1.46, 2.4, 3.5, 4.9, 8.0]
    ys = [low, 0.43, 0.24, -0.04, -0.33, -0.33]
    return float(np.interp(m, xs, ys))


def measure(true_pair, rng, low=0.43, noise_mult=1.0):
    shared = rng.normal(0, 0.28 * noise_mult)
    scale = rng.normal(1.0, 0.04)
    out = []
    for m in true_pair:
        e = bias_at(m, low) + shared + rng.normal(0, 0.255 * noise_mult)
        out.append(max((m + e) * scale, 0.05))
    return out


def people(kind, n, rng, sev=(0.0, 2.0)):
    pop = []
    for _ in range(n):
        mp = max(rng.normal(3.2, 0.85), 1.5)
        d = rng.normal(0, 0.58)
        od, os_ = max(mp + d / 2, 1.2), max(mp - d / 2, 1.2)
        if kind == "unilateral":
            aff = rng.uniform(*sev)
            if rng.random() < 0.5:
                od = aff
            else:
                os_ = aff
        elif kind == "bilateral":
            od, os_ = rng.uniform(0.5, 2.0), rng.uniform(0.5, 2.0)
        pop.append((od, os_))
    return pop


def run_rule(pop, cfg, rng, low, noise_mult, correct_bias=False):
    cnt = {"normal": 0, "refer": 0, "inconclusive": 0}
    for t in pop:
        m = measure(t, rng, low, noise_mult)
        if correct_bias:
            m = [max(x - bias_at(x, 0.43), 0.05) for x in m]                 # تصحيح انحياز معروف من E2 (الحد الأدنى 0.43 فقط)
        lm = [LidMeasurement(True, "", mrd1_px=x * PPM, mrd1_mm=x) for x in m]
        cnt[decide_ptosis(lm[0], lm[1], PPM, cfg)["decision"]] += 1
    return {k: round(v / len(pop), 3) for k, v in cnt.items()}


def rules():
    base = load_cfg()
    legacy = {k: v for k, v in base.items() if k not in ("abs_sd_mm", "asym_sd_mm")}
    cand = {**legacy, "abs_sd_mm": 0.38, "asym_sd_mm": 0.36}
    return {"legacy": legacy, "adr27_uncertainty": cand}


def run(n=20000, seed=0):
    rng = np.random.default_rng(seed)
    out = {}
    for low, nm in ((0.43, 1.0), (0.9, 1.0), (0.43, 1.5)):
        sc = {}
        for name, cfg in rules().items():
            r = {"healthy": run_rule(people("healthy", n, rng), cfg, rng, low, nm)}
            for lab, sev in (("unilateral_mild_1.5_2.0", (1.5, 2.0)), ("unilateral_moderate_0.5_1.5", (0.5, 1.5)), ("unilateral_severe_0_0.5", (0.0, 0.5))):
                r[lab] = run_rule(people("unilateral", n // 4, rng, sev), cfg, rng, low, nm)
            r["bilateral_0.5_2.0"] = run_rule(people("bilateral", n // 4, rng), cfg, rng, low, nm)
            sc[name] = r
        sc["adr27_uncertainty_plus_bias_correction"] = {"healthy": run_rule(people("healthy", n, rng), rules()["adr27_uncertainty"], rng, low, nm, True),
                                                        "unilateral_moderate_0.5_1.5": run_rule(people("unilateral", n // 4, rng, (0.5, 1.5)), rules()["adr27_uncertainty"], rng, low, nm, True)}
        out[f"low_bias_{low}_noise_x{nm}"] = sc
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20000)
    print(json.dumps(run(ap.parse_args().n), indent=1))
