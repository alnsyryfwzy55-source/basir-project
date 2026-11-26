"""تقدير قصر النظر بطريقة النقطة البعيدة (مسار الأخطاء الانكسارية، ADR-24). **فرضية فيزيائية تحتاج تحققاً**: لم أجد لها أرقام دقة منشورة محكّمة بعد.

الفكرة: العين القصيرة النظر بمقدار M ديوبتر ترى بوضوح دون ذلك حتى نقطة بعيدة FP = 1/M متراً. فوقها يتشوّش الحرف بقدر تشوّش دائرة قطرها ≈ (قطر الحدقة p) × (انحراف التركيز).
نعدّ الحرف «غير مقروء» حين يبلغ التشوّش k أضعاف عرض خط الحرف: p·(d/FP − 1) = k·s فتكون **المسافة النهائية خطية في عرض الخط**: d = FP + (FP·k/p)·s.
فنقيس المسافة النهائية لعدة أحجام s ونأخذ **المقطع** (s → 0) = FP، ثم M = 1/FP. هكذا يزول أثر حجم الحرف وقطر الحدقة دون معايرة بشخص.
حدود النموذج: عمق البؤرة يضيف تسامحاً ΔD0 يجعل التقدير أدنى بمقدار ΔD0 (نحو 0.1 إلى 0.4 ديوبتر)؛ وتفاوت تقدير المسافة ومعيار «غير مقروء» يُدخلان ضجيجاً.
"""
from __future__ import annotations

import numpy as np

B = 2000
SEED = 1234
MIN_POINTS = 6
MIN_SIZES = 3
MIN_FP_M = 0.15


def fit_far_point(sizes_mm, dist_m) -> dict:
    """انحدار d = FP + β·s. يرجع الديوبتر M = 1/FP مع فاصل 95% (إعادة عينة حتمية)، أو سبب الرفض."""
    s, d = np.asarray(sizes_mm, float), np.asarray(dist_m, float)
    out = {"n_points": int(len(s))}
    if len(s) != len(d) or len(s) < MIN_POINTS or len(set(np.round(s, 6))) < MIN_SIZES:
        return {**out, "ok": False, "reason": f"need >= {MIN_POINTS} endpoints over >= {MIN_SIZES} letter sizes"}
    if (d <= 0).any() or (s <= 0).any():
        return {**out, "ok": False, "reason": "sizes and distances must be positive"}

    def ols(ss, dd):
        A = np.vstack([np.ones_like(ss), ss]).T
        (fp, beta), *_ = np.linalg.lstsq(A, dd, rcond=None)
        return fp, beta
    fp, beta = ols(s, d)
    out.update(far_point_m=float(fp), slope_m_per_mm=float(beta))
    if beta < -1e-3:
        return {**out, "ok": False, "reason": "larger letters were read from a shorter distance: inconsistent measurements"}
    if fp < MIN_FP_M:
        return {**out, "ok": False, "reason": f"estimated far point {fp:.2f} m is too close to be plausible (check the distances)"}
    rng = np.random.default_rng(SEED)
    fps = []
    for _ in range(B):
        i = rng.integers(0, len(s), len(s))
        if len(set(np.round(s[i], 6))) < 2:
            continue
        f, _b = ols(s[i], d[i])
        if f > 0:
            fps.append(f)
    lo, hi = np.percentile(fps, [2.5, 97.5]) if len(fps) > 100 else (np.nan, np.nan)
    m = 1.0 / fp
    out.update(ok=True, myopia_d=float(m), myopia_ci95=[float(1.0 / hi) if hi > 0 else None, float(1.0 / lo) if lo > 0 else None], sphere_d=float(-m))
    return out


def classify(res: dict, low=0.5, high=6.0) -> str:
    """تصنيف بتعريف IMI (قصر النظر SE ≤ −0.50 D، العالي ≤ −6.00 D) مع فاصل الثقة: لا يُحكم إن عبر الفاصل الحد."""
    if not res.get("ok"):
        return "inconclusive"
    lo, hi = res["myopia_ci95"]
    if lo is None or hi is None:
        return "inconclusive"
    if hi < low:
        return "none"
    if lo >= high:
        return "high"
    if lo >= low:
        return "myopia"
    return "inconclusive"
