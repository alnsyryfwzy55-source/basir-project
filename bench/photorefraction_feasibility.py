"""دراسة جدوى التصوير الانكساري اللامركزي بفلاش الهاتف (ADR-30، نموذج بصري هندسي من الدرجة الأولى، لا بيانات حقيقية).

النموذج (بصريات هندسية، نقطة مضيئة وفتحة كاميرا): العين ذات خطأ انكساري A (ديوبتر، قصر النظر موجب: الأشعة الخارجة من الحدقة تتقارب في النقطة البعيدة على بُعد 1/A).
على مستوى الكاميرا (بُعد z) يعبر الشعاع الخارج من نقطة الحدقة p (ملم، على محور إزاحة الفلاش) عند x(p) = e + p(1 − zA)، حيث e إزاحة الفلاش عن الكاميرا.
تلتقط الكاميرا الضوء من نقطة الحدقة p إذا |x(p)| ≤ h، حيث h = (a + s)/2 + z·θ (a قطر فتحة الكاميرا، s حجم المصدر، θ نصف زاوية تشتت الانعكاس الشبكي بالراديان: تفسر لماذا تظهر «العين الحمراء» بإزاحة بضعة ملم).
النتيجة: جزء الحدقة المضاء f(A) (هلال) يعتمد على A وz وe وقطر الحدقة D. نحسب: النطاق القابل للقياس والدقة النظرية بدلالة دقة البكسل.
محاذير: ليس مُتحقَّقاً منه على بيانات حقيقية؛ يعطي اتجاهات تصميم لا دقة مطلقة. المعاملات (a وs وθ وe) افتراضات تُمسح، لا قياسات لهاتف بعينه.

    python -m bench.photorefraction_feasibility
"""
from __future__ import annotations

import math

import numpy as np

PX_MM_AT_40CM = 7.7           # قياس S10+ cam0 (reports/camera_probe_s10plus.md)


def lit_fraction(A, z, e, D, a=2.5, s=3.0, theta=0.005):
    """جزء مساحة الحدقة (قرص قطره D) المضاء؛ band على محور الإزاحة: |e + p(1−zA)| ≤ h."""
    h = (a + s) / 2 + z * theta * 1000.0           # ملم (z بالمتر، θ راديان)
    k = 1.0 - z * A
    r = D / 2
    if abs(k) < 1e-9:
        return 1.0 if abs(e) <= h else 0.0
    lo, hi = sorted(((-h - e) / k, (h - e) / k))
    lo, hi = max(lo, -r), min(hi, r)
    if hi <= lo:
        return 0.0
    # مساحة قطاع القرص بين p=lo وp=hi
    def seg(x):
        x = max(-r, min(r, x))
        return x * math.sqrt(max(r * r - x * x, 0.0)) + r * r * math.asin(x / r)
    return (seg(hi) - seg(lo)) / (math.pi * r * r)


def signed_lit(A, z, e, D, a=2.5, s=3.0, theta=0.005):
    """مقياس موقّع: (مساحة المضاء على جانب الفلاش − على الجانب الآخر) / مساحة الحدقة؛ يفصل إشارة الخطأ (جانب الهلال) ويقل غموض f غير الموقّع."""
    h = (a + s) / 2 + z * theta * 1000.0
    k = 1.0 - z * A
    r = D / 2
    if abs(k) < 1e-9:
        return 0.0 if abs(e) <= h else 0.0
    lo, hi = sorted(((-h - e) / k, (h - e) / k))
    lo, hi = max(lo, -r), min(hi, r)
    if hi <= lo:
        return 0.0
    def seg(x):
        x = max(-r, min(r, x))
        return x * math.sqrt(max(r * r - x * x, 0.0)) + r * r * math.asin(x / r)
    pos = max(seg(hi) - seg(max(lo, 0.0)), 0.0) if hi > 0 else 0.0
    neg = max(seg(min(hi, 0.0)) - seg(lo), 0.0) if lo < 0 else 0.0
    return (pos - neg) / (math.pi * r * r)


def coverage(z, e, D, lo=-2.0, hi=6.0, sig_max=0.5, **kw):
    """نسبة مدى الانكسار الهدف [lo, hi] الذي تكون فيه الدقة النظرية ≤ sig_max ديوبتر والمقياس الموقّع رتيباً موضعياً."""
    As = np.arange(lo, hi + 1e-9, 0.05)
    m = np.array([signed_lit(A, z, e, D, **kw) for A in As])
    ppm = PX_MM_AT_40CM * 0.4 / z
    sigma_m = 0.5 / (ppm * D)
    dm = np.abs(np.gradient(m, As))
    sA = np.where(dm > 1e-6, sigma_m / np.maximum(dm, 1e-9), np.inf)
    return float((sA <= sig_max).mean()), float(np.median(sA[np.isfinite(sA)])) if np.isfinite(sA).any() else None


def analyse(z, e, D, **kw):
    As = np.arange(-10.0, 10.01, 0.05)
    f = np.array([lit_fraction(A, z, e, D, **kw) for A in As])
    ppm = PX_MM_AT_40CM * 0.4 / z
    sigma_px = 0.5                                    # دقة حافة الهلال بالبكسل (افتراض متحفظ)
    sigma_f = sigma_px / (ppm * D)                    # خطأ جزء المساحة تقريباً = خطأ العرض / القطر
    df = np.gradient(f, As)
    ok = (f > 0.02) & (f < 0.98) & (np.abs(df) > 1e-4)
    sA = np.where(ok, sigma_f / np.maximum(np.abs(df), 1e-9), np.inf)
    good = sA <= 0.5
    # أطول مدى متصل بدقة ≤ 0.5 D
    best = (0, 0, 0)
    start = None
    for i, g in enumerate(list(good) + [False]):
        if g and start is None:
            start = i
        if not g and start is not None:
            span = As[i - 1] - As[start]
            if span > best[0]:
                best = (span, As[start], As[i - 1])
            start = None
    return {"range_D": float(best[0]), "from": float(best[1]), "to": float(best[2]), "pupil_px": float(D * ppm),
            "median_sigmaA_in_range": float(np.median(sA[good])) if good.any() else None, "null_at_D": 1.0 / z}


def sweep():
    rows = []
    for z in (0.4, 0.6, 1.0):
        for e in (4, 8, 12, 20):
            for D in (3.0, 5.0, 7.0):
                rows.append({"z": z, "e": e, "D": D, **analyse(z, e, D)})
    return rows


def coverage_table():
    rows = []
    for z in (0.4, 0.6, 1.0):
        for e in (4, 8, 12, 20):
            for D in (3.0, 5.0, 7.0):
                c05, _ = coverage(z, e, D, sig_max=0.5)
                c10, _ = coverage(z, e, D, sig_max=1.0)
                rows.append({"z": z, "e": e, "D": D, "pupil_px": D * PX_MM_AT_40CM * 0.4 / z, "cover_sig05": c05, "cover_sig10": c10})
    return rows


if __name__ == "__main__":
    print("نسبة المدى الهدف [-2,+6] D (قصر النظر موجب) التي تتحقق فيها دقة نظرية ≤0.5 D و≤1.0 D (مقياس موقّع، حافة ±0.5 بكسل)")
    print("z(m) e(mm) D(mm) pupil_px  cover≤0.5D  cover≤1.0D")
    for r in coverage_table():
        print(f"{r['z']:.1f}  {r['e']:>3}  {r['D']:.0f}  {r['pupil_px']:6.0f}    {r['cover_sig05']:.0%}      {r['cover_sig10']:.0%}")
