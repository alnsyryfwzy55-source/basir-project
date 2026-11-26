"""دوران معروف (المرحلة 1، بوابة «دوران معروف»): معايرة معامل هيرشبرغ على نموذج ثم قياس الخطأ بدرجات المنشور.

الخط: صور بدوران معروف ← مركز الحوف واللمعة (core/geometry/eye_target) ← متجه بالملم ← معامل خطي يُقدَّر على نصف الزوايا
(المعايرة) ويُحكم على النصف الآخر (التحقق). 1 درجة منشور = 100*tan(الزاوية).
تنبيه: الاصطناعي بلا جفن ولا انكسار ولا ضجيج بصري حقيقي، فالرقم تفاؤلي ولا يحلّ محل النموذج الميكانيكي (المرحلة 3).
"""
from __future__ import annotations

import numpy as np

from core.geometry.eye_target import glint_to_limbus_vector, locate_iris
from synthetic.eye_model import EyeModel, render

GATE_RMS_PD = 0.5          # من بوابة المرحلة 1 (مسودة غير مجمّدة)


def pd_to_deg(pd: float) -> float:
    return float(np.degrees(np.arctan(pd / 100.0)))


def measure_vector_mm(m: EyeModel, yaw_deg: float, pitch_deg: float, seed: int = 0, noise: float = 2.0, blur: float = 0.8) -> np.ndarray:
    rng = np.random.default_rng(seed)
    img, _ = render(m, yaw_deg, pitch_deg, noise_sigma=noise, blur_sigma=blur, rng=rng)
    c, r = locate_iris(img)
    v, _, _ = glint_to_limbus_vector(img, c, r)
    return np.array(v) / m.px_per_mm


def run(pd_grid=None, m: EyeModel | None = None, axis: str = "yaw") -> dict:
    """يعاير على الزوايا الزوجية الترتيب ويحكم على الفردية (لا تداخل)."""
    m = m or EyeModel()
    grid = np.arange(0, 41, 2.0) if pd_grid is None else np.asarray(pd_grid, float)
    sgn = np.concatenate([-grid[:0:-1], grid])                       # من -40 إلى +40
    comp = 0 if axis == "yaw" else 1
    vecs = np.array([measure_vector_mm(m, *( (pd_to_deg(abs(p)) * np.sign(p), 0.0) if axis == "yaw" else (0.0, pd_to_deg(abs(p)) * np.sign(p)) ), seed=i)[comp]
                     for i, p in enumerate(sgn)])
    cal, test = np.arange(len(sgn)) % 2 == 0, np.arange(len(sgn)) % 2 == 1
    # خطي: PD = k * ملم. فردي ثلاثي: PD = k1 * ملم + k3 * ملم^3 (مركز بيضاوي الحوف يزيحه المنظور بطريقة فردية مع الزاوية)
    A1 = vecs[cal][:, None]
    k = float(np.linalg.lstsq(A1, sgn[cal], rcond=None)[0][0])
    A3 = np.stack([vecs[cal], vecs[cal] ** 3], 1)
    k13 = np.linalg.lstsq(A3, sgn[cal], rcond=None)[0]
    e1 = k * vecs[test] - sgn[test]
    e3 = k13[0] * vecs[test] + k13[1] * vecs[test] ** 3 - sgn[test]
    rms = lambda e: float(np.sqrt(np.mean(e ** 2)))
    return {"linear": {"pd_per_mm": k, "mm_per_pd": 1 / abs(k), "rms_pd": rms(e1), "max_abs_pd": float(np.abs(e1).max())},
            "odd_cubic": {"coef": [float(c) for c in k13], "rms_pd": rms(e3), "max_abs_pd": float(np.abs(e3).max())},
            "n_test": int(test.sum()), "gate_rms_pd": GATE_RMS_PD,
            "passed_on_synthetic_only": bool(min(rms(e1), rms(e3)) <= GATE_RMS_PD)}
