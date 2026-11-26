"""فواصل الثقة اللازمة لبوابات المرحلة 0 (قاعدة 5: الحكم بحد فاصل الثقة 95% لا بالقيمة المتوسطة).

- wilson_interval: للنسب (حساسية، نوعية، نسب الكشف). طريقة Wilson كما في المواصفات.
- std_ci: فاصل ثقة للانحراف المعياري بتوزيع كاي-تربيع، بلا اعتماد على scipy.

تحذير في std_ci: يفترض أن العينات مستقلة. متوسطات النوافذ المتجاورة قد ترتبط (انجراف بطيء)،
فالفاصل الحقيقي أوسع، والحد الأعلى هنا متفائل قليلاً. لذلك تُنشر معه درجات الحرية المستعملة.
"""
from __future__ import annotations

import math


def wilson_interval(k: int, n: int, conf: float = 0.95) -> tuple[float, float]:
    if n <= 0 or not 0 <= k <= n:
        raise ValueError("need 0 <= k <= n and n > 0")
    z = _norm_ppf(0.5 + conf / 2)
    p = k / n
    d = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def _norm_ppf(p: float) -> float:
    """معكوس التوزيع الطبيعي بالتنصيف على erf (دقة كافية، بلا scipy)."""
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _gammainc_lower_reg(a: float, x: float) -> float:
    if x <= 0:
        return 0.0
    if x < a + 1:  # سلسلة
        term = s = 1.0 / a
        n = a
        for _ in range(10_000):
            n += 1
            term *= x / n
            s += term
            if abs(term) < abs(s) * 1e-15:
                break
        return s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    # كسر مستمر (Lentz) للجزء العلوي
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, 10_000):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < 1e-15:
            break
    return 1 - math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_cdf(x: float, df: float) -> float:
    return _gammainc_lower_reg(df / 2, x / 2)


def chi2_ppf(q: float, df: float) -> float:
    lo, hi = 0.0, max(10.0, df * 10)
    while chi2_cdf(hi, df) < q:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2
        if chi2_cdf(mid, df) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def std_ci(sd: float, df: float, conf: float = 0.95) -> tuple[float, float]:
    """فاصل ثقة ثنائي الطرف للانحراف المعياري (درجات الحرية df)."""
    if df <= 0:
        raise ValueError("df must be positive")
    a = (1 - conf) / 2
    return sd * math.sqrt(df / chi2_ppf(1 - a, df)), sd * math.sqrt(df / chi2_ppf(a, df))


def std_upper(sd: float, df: float, conf: float = 0.95) -> float:
    """حد أعلى أحادي الطرف عند الثقة conf للانحراف المعياري (للبوابات من نوع «لا يتجاوز»)."""
    return sd * math.sqrt(df / chi2_ppf(1 - conf, df))
