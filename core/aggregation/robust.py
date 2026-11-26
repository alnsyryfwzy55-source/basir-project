"""تجميع القياسات عبر الإطارات بمتوسط مقاوم للقيم الشاذة مع فاصل ثقة (FR-11).

1. رفض الشاذ بالانحراف المطلق الوسيط (MAD): |x - median| > k * 1.4826 * MAD.
2. متوسط المقبولين. الإطارات المتجاورة مترابطة (حركة بطيئة)، فتُحسب العينة الفعالة
   n_eff = n (1 - rho) / (1 + rho) من الارتباط الذاتي من الرتبة 1، ويُبنى فاصل t عليها. هذا يوسّع الفاصل ولا يضيّقه.
3. عدد الإطارات الصالحة أقل من الحد الأدنى = خطأ صريح (NFR-05: لا نتيجة من بيانات غير كافية).
الحتمية: لا عشوائية هنا.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import stats

MAD_K = 3.5          # مبدئي (قياسي في الأدبيات الإحصائية)، يُعاير على بيانات حقيقية في المرحلة 1
MIN_FRAMES = 30      # مبدئي: نصف ثانية عند 60 إطاراً/ث


class InsufficientFrames(ValueError):
    pass


@dataclass(frozen=True)
class RobustMean:
    mean: float
    ci95: tuple[float, float]
    n_total: int
    n_used: int
    n_eff: float
    rejected_fraction: float


def _inlier_mask(x: np.ndarray, k: float) -> np.ndarray:
    med = np.median(x)
    mad = np.median(np.abs(x - med))
    if mad == 0:                                  # سلسلة شبه ثابتة: نستعمل الانحراف المعياري كاحتياط
        sd = np.std(x)
        return np.ones(len(x), bool) if sd == 0 else np.abs(x - med) <= k * sd
    return np.abs(x - med) <= k * 1.4826 * mad


def _lag1(x: np.ndarray) -> float:
    d = x - x.mean()
    den = float(np.sum(d * d))
    if len(x) < 3 or den == 0:
        return 0.0
    return float(np.clip(np.sum(d[:-1] * d[1:]) / den, 0.0, 0.95))


def robust_mean_ci(values, conf: float = 0.95, k: float = MAD_K, min_frames: int = MIN_FRAMES) -> RobustMean:
    x = np.asarray(values, float)
    x = x[np.isfinite(x)]
    n_total = len(x)
    keep = _inlier_mask(x, k) if n_total else np.zeros(0, bool)
    return _summarize(x, keep, n_total, conf, min_frames)


def _summarize(x, keep, n_total, conf, min_frames) -> RobustMean:
    xi = x[keep]
    if len(xi) < min_frames:
        raise InsufficientFrames(f"{len(xi)} usable frames < {min_frames}")
    rho = _lag1(xi)
    n_eff = max(len(xi) * (1 - rho) / (1 + rho), 2.0)
    sd = float(np.std(xi, ddof=1))
    se = sd / np.sqrt(n_eff)
    t = float(stats.t.ppf(0.5 + conf / 2, n_eff - 1))
    m = float(xi.mean())
    return RobustMean(m, (m - t * se, m + t * se), n_total, len(xi), float(n_eff), 1 - len(xi) / n_total)


def robust_mean_ci_2d(values, conf: float = 0.95, k: float = MAD_K, min_frames: int = MIN_FRAMES) -> tuple[RobustMean, RobustMean]:
    """متجه (N,2): يُرفض الإطار إن شذّ في أي محور، فيبقى المحوران على المقبولين أنفسهم."""
    x = np.asarray(values, float)
    x = x[np.isfinite(x).all(axis=1)]
    keep = _inlier_mask(x[:, 0], k) & _inlier_mask(x[:, 1], k) if len(x) else np.zeros(0, bool)
    return (_summarize(x[:, 0], keep, len(x), conf, min_frames), _summarize(x[:, 1], keep, len(x), conf, min_frames))
