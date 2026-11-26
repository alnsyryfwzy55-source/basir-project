"""تحويل متجه (اللمعة − مركز الحوف) بالملم إلى دوران العين بدرجات المنشور (هيرشبرغ، FR-13).

التحويل فردي ثلاثي لكل محور: PD = a1·v + a3·v³ (المنظور يزيح مركز بيضاوي الحوف بطريقة فردية مع الزاوية؛ انظر bench/rotation_calibration).
الدوران المحسوب هو **انحراف محور العين عن الخط الواصل بين العين والكاميرا (مصدر الضوء)**؛ فإن ثبّت الشخص نظره على هدف ملاصق للعدسة
(بروتوكول التصوير) فهو انحراف العين عن التثبيت. الإشارة: x موجب = دوران نحو يمين الصورة، y موجب = دوران لأسفل الصورة. المتجه يعاكس الدوران.
**المعاملات المخزَّنة اصطناعية فقط** (configs/calibration_synthetic_v1.yaml)؛ المعامل السريري يُعايَر على النموذج الميكانيكي (قاعدة المرحلة 3).
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import yaml

_CAL = Path(__file__).resolve().parents[2] / "configs" / "calibration_synthetic_v1.yaml"


@dataclass(frozen=True)
class AxisCal:
    a1: float
    a3: float

    def pd(self, v_mm: float) -> float:
        return self.a1 * v_mm + self.a3 * v_mm ** 3

    def slope(self, v_mm: float) -> float:
        """d(PD)/d(mm) عند v (لانتشار عدم اليقين)."""
        return self.a1 + 3 * self.a3 * v_mm ** 2


@dataclass(frozen=True)
class EyeCal:
    x: AxisCal
    y: AxisCal
    source: str


def fit_axis(v_mm: np.ndarray, pd: np.ndarray) -> AxisCal:
    v, pd = np.asarray(v_mm, float), np.asarray(pd, float)
    if v.size < 5 or v.size != pd.size:
        raise ValueError("need at least 5 matching samples")
    coef = np.linalg.lstsq(np.stack([v, v ** 3], 1), pd, rcond=None)[0]
    return AxisCal(float(coef[0]), float(coef[1]))


def load_calibration(path: Path | None = None) -> dict[str, EyeCal]:
    d = yaml.safe_load((path or _CAL).read_text(encoding="utf-8"))
    return {k: EyeCal(AxisCal(**v["x"]), AxisCal(**v["y"]), d["source"]) for k, v in d["eyes"].items()}


@dataclass(frozen=True)
class Cal2D:
    """معايرة ثنائية الأبعاد (للاتجاهات التسعة): الدوران (x,y) بدرجات المنشور من (vx,vy) ملم بحدود فردية حتى الدرجة الثالثة
    (الانعكاس يتغير مع زاوية القرنية في الاتجاهين معاً، فالمعايرة المحورية المنفصلة لا تكفي بعيداً عن المركز)."""
    cx: tuple
    cy: tuple
    source: str

    @staticmethod
    def features(vx, vy):
        vx, vy = np.asarray(vx, float), np.asarray(vy, float)
        return np.stack([vx, vy, vx ** 3, vx ** 2 * vy, vx * vy ** 2, vy ** 3], -1)

    def rot(self, vx: float, vy: float) -> tuple[float, float]:
        f = self.features(vx, vy)
        return float(f @ np.array(self.cx)), float(f @ np.array(self.cy))


def fit_2d(vx, vy, rot_x, rot_y, source: str = "synthetic") -> Cal2D:
    vx, vy = np.asarray(vx, float), np.asarray(vy, float)
    if vx.size < 12 or not (vx.size == vy.size == len(rot_x) == len(rot_y)):
        raise ValueError("need at least 12 matching samples")
    A = Cal2D.features(vx, vy)
    cx = np.linalg.lstsq(A, np.asarray(rot_x, float), rcond=None)[0]
    cy = np.linalg.lstsq(A, np.asarray(rot_y, float), rcond=None)[0]
    return Cal2D(tuple(float(c) for c in cx), tuple(float(c) for c in cy), source)


_CAL2D = Path(__file__).resolve().parents[2] / "configs" / "calibration_synthetic_2d_v1.yaml"


def load_calibration_2d(path: Path | None = None) -> dict[str, Cal2D]:
    d = yaml.safe_load((path or _CAL2D).read_text(encoding="utf-8"))
    return {k: Cal2D(tuple(v["cx"]), tuple(v["cy"]), d["source"]) for k, v in d["eyes"].items()}
