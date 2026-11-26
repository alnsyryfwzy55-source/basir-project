"""مقدِّر بايزي تكيفي لعتبة حدة البصر (logMAR) باختيار قسري من 4 اتجاهات (Landolt C).

نموذج السيكومتري: P(صح | حجم x، عتبة θ) = γ + (1 − γ − λ)·logistic((x − θ)/s)، γ = 0.25 (تخمين)، λ = 0.02 (غفلة)، s = 0.05 logMAR.
العتبة هي الحجم الذي يعطي منتصف المدى بين التخمين والكمال (≈ 62% صحيح) وهي تعريف Landolt القياسي. اللاحقة (posterior) على شبكة، ويُبلَّغ
المتوسط **وفاصل ثقة 95%** (من اللاحقة). الحجم التالي = متوسط اللاحقة + إزاحة (نقطة ذات معلومات عالية)؛ تتوقف التجربة بعد الحد الأدنى إن ضاق الفاصل.
حدّ الأدنى `lo`: دونه لا يُرسم الرمز بسلام فالنتيجة «أفضل من lo» (floor)، وحدّ الأعلى `hi`: فوقه «لا يرى أكبر رمز» (ceiling).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

GAMMA, LAPSE, SLOPE_S = 0.25, 0.02, 0.05


def p_correct(x, theta, s: float = SLOPE_S, gamma: float = GAMMA, lapse: float = LAPSE):
    return gamma + (1.0 - gamma - lapse) / (1.0 + np.exp(-(np.asarray(x) - np.asarray(theta)) / s))


@dataclass
class AdaptiveAcuity:
    lo: float
    hi: float
    prior_mean: float = 0.3
    prior_sd: float = 0.4
    offset: float = 0.05
    min_trials: int = 12
    max_trials: int = 30
    stop_sd: float = 0.03
    grid: np.ndarray = field(init=False)
    logpost: np.ndarray = field(init=False)
    history: list = field(default_factory=list)

    def __post_init__(self):
        if not self.hi > self.lo:
            raise ValueError("hi must exceed lo")
        self.grid = np.arange(self.lo - 0.3, self.hi + 0.3 + 1e-9, 0.01)
        self.logpost = -0.5 * ((self.grid - self.prior_mean) / self.prior_sd) ** 2

    def _post(self):
        p = np.exp(self.logpost - self.logpost.max())
        return p / p.sum()

    def stats(self) -> dict:
        p = self._post()
        mean = float((p * self.grid).sum())
        sd = float(np.sqrt((p * (self.grid - mean) ** 2).sum()))
        c = np.cumsum(p)
        lo95, hi95 = float(self.grid[np.searchsorted(c, 0.025)]), float(self.grid[min(np.searchsorted(c, 0.975), len(c) - 1)])
        return {"mean": mean, "sd": sd, "ci95": [lo95, hi95], "p_below_lo": float(p[self.grid < self.lo].sum()), "p_above_hi": float(p[self.grid > self.hi].sum())}

    def next_size(self) -> float:
        x = self.stats()["mean"] + self.offset
        return float(np.clip(round(x, 2), self.lo, self.hi))

    def update(self, size: float, correct: bool) -> None:
        pc = p_correct(size, self.grid)
        self.logpost += np.log(pc if correct else 1.0 - pc)
        self.history.append((float(size), bool(correct)))

    @property
    def done(self) -> bool:
        n = len(self.history)
        return n >= self.max_trials or (n >= self.min_trials and self.stats()["sd"] <= self.stop_sd)

    def result(self) -> dict:
        s = self.stats()
        out = {"logmar": round(s["mean"], 3), "ci95": [round(v, 3) for v in s["ci95"]], "n_trials": len(self.history), "limit": None}
        if s["p_below_lo"] > 0.5:
            out["limit"] = "floor"        # أفضل من lo
        elif s["p_above_hi"] > 0.5:
            out["limit"] = "ceiling"      # لا يرى أكبر رمز
        return out
