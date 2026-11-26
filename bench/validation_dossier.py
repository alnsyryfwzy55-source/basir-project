"""يجمع ملف أدلة التحقق للبحث: مستوى الدليل لكل فحص من الإعداد المرقم، نتائج الإجهاد الاصطناعي، وخطة أحجام العينات للانتقال إلى المستوى التالي.

    python -m bench.validation_dossier [--out reports/validation_dossier.md]
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from core.report.evidence import load_cfg

ROOT = Path(__file__).resolve().parents[1]


def n_prop(p: float, d: float) -> int:
    """حجم عينة تقدير نسبة (الحساسية أو النوعية) بنصف عرض فاصل d: n = 1.96² p(1−p)/d² (معادلة docs/specification.md)."""
    return math.ceil(1.96 ** 2 * p * (1 - p) / d ** 2)


def n_loa(sd: float, half_width: float) -> int:
    """حجم عينة تحديد حدود التوافق (Bland-Altman) بنصف عرض فاصل الثقة لكل حد: SE(LoA) ≈ SD·√(3/n) (Bland وAltman 1999)."""
    return math.ceil((1.96 * math.sqrt(3) * sd / half_width) ** 2)


def main(out: Path) -> None:
    cfg = load_cfg()
    L = ["# ملف أدلة التحقق (للبحث العلمي)", "",
         "> مولَّد آلياً بـ `bench/validation_dossier.py` من `configs/evidence_levels_v1.yaml` وتقارير المشروع. لا يدّعي دقة سريرية: كل بند يبيّن مستوى دليله ومصدره والخطوة اللازمة لرفعه.", "",
         f"إصدار الإعداد: `{cfg['version']}` ({cfg['status']})", "", "## 1) مستوى الدليل لكل فحص", "",
         "| الفحص | المستوى | الأساس | المصدر | لرفع المستوى |", "| --- | --- | --- | --- | --- |"]
    for k, m in cfg["modules"].items():
        L.append(f"| {k} | {cfg['levels'][m['level']]['label_ar']} | {m['basis']} | `{m['source']}` | {m['next']} |")
    L += ["", "تعريف المستويات: فحص مساعد = أداة معروفة سريرياً ومنطقها مختبَر؛ قياس تقديري = تحقق جزئي على بيانات عامة أو محاكاة؛ مؤشر أولي = معايرة اصطناعية فقط.", ""]
    stress = ROOT / "reports" / "stress_stage456.json"
    if stress.exists():
        s = json.loads(stress.read_text(encoding="utf-8"))
        L += ["## 2) اختبار الإجهاد الاصطناعي (الحول الكامن، اتجاهات النظر، الرأرأة)", "", f"n = {s['n_per_cell']} تسلسلاً لكل خلية. اصطناعي ودائري جزئياً (المولِّد والمحلّل من المشروع نفسه): يثبت المنطق لا الفيزياء.", ""]
        bad = [r for r in s["cover"] if r["kind"] != "normal" and r["normal"] > 0] + [r for r in s["nystagmus"] if r["amp_pd"] >= 3 and r["normal"] > 0] + [r for r in s["gaze9"] if r["case"] != "orthophoria" and r["normal"] > 0]
        L.append(f"- «سليم» خاطئ على حالات مرضية في الاختبار: **{len(bad)} خلية من {sum(1 for r in s['cover'] if r['kind'] != 'normal') + sum(1 for r in s['nystagmus'] if r['amp_pd'] >= 3) + sum(1 for r in s['gaze9'] if r['case'] != 'orthophoria')}**.")
        for r in bad:
            L.append(f"  - {({k: v for k, v in r.items() if k in ('fps', 'noise_px', 'kind', 'case', 'freq_hz', 'amp_pd', 'normal')})}")
        L.append("- «إحالة» خاطئة على سليم: " + str(sum(1 for r in s['cover'] + s['nystagmus'] + s['gaze9'] if (r.get('kind') == 'normal' or r.get('amp_pd') == 0 or r.get('case') == 'orthophoria') and r['refer'] > 0)) + " خلية.")
        L.append("")
    L += ["## 3) حجم العينة للانتقال إلى البوابات السريرية (حساب لا ادعاء)", "",
          "| الهدف | المعادلة | الحجم |", "| --- | --- | --- |",
          f"| حساسية متوقعة 90% بنصف فاصل 0.10 | 1.96²·p(1−p)/d² | {n_prop(0.90, 0.10)} حالة إيجابية |",
          f"| حساسية متوقعة 85% بنصف فاصل 0.10 | نفسها | {n_prop(0.85, 0.10)} حالة إيجابية |",
          f"| نوعية متوقعة 90% بنصف فاصل 0.10 | نفسها | {n_prop(0.90, 0.10)} حالة سليمة |",
          f"| حدود التوافق لـ MRD1 (SD=0.5 ملم، نصف فاصل 0.25) | Bland وAltman: (1.96√3·SD/h)² | {n_loa(0.5, 0.25)} عين |",
          f"| حدود التوافق للانحراف (SD=1 درجة منشور، نصف فاصل 0.5) | نفسها | {n_loa(1.0, 0.5)} عين |",
          "", "المرجع في docs/specification.md: بوابة المرحلة 2 تطلب 40 شخصاً (80 عيناً) منهم 15 تدلياً؛ الحساب أعلاه يبيّن أن 80 عيناً تكفي لحدود التوافق لكنها **لا** تكفي لتضييق فاصل الحساسية (يلزم نحو 35 إلى 49 حالة إيجابية).", "",
          "## 4) ما يمكن إنجازه بلا مرضى ولا فيديو (الخطوة التالية)", "",
          "1. تجميع صور الأصحاء بالتطبيق نفسه (بموافقة): تُقاس بها **التكرارية** (جلستان، NFR-03) وأداء الفئات (القزحية الداكنة، النظارات، NFR-07) دون مرجع سريري، وتعطي مدى الطبيعي لكل بند.",
          "2. نموذج العين الميكانيكي وقدمة لمعايرة هيرشبرغ (المرحلة 3).",
          "3. دوائر مطبوعة معروفة القطر لحافة الحدقة (المرحلة 6).", "4. تسجيل فيديو التغطية بغطاء معتم للمرحلتين 4 و5.", ""]
    out.write_text("\n".join(L), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "reports" / "validation_dossier.md")
    main(ap.parse_args().out)
