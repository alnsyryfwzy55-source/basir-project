"""قياس عين واحدة في إطار واحد: قناع ← رمش؟ ← حوف من القناع ← تنقيح دون بكسل على الأصل ← لمعة ← متجه (لمعة − مركز الحوف).

يجمع حلقات المرحلة 1 في دالة واحدة تُنتج مدخل سطر `frames.jsonl` للعين (عقد المواصفات). لا يخمّن: أي حلقة تفشل ← `ok=False` مع سبب مكتوب
(غير حاسم، قاعدة 16)، ولا يُرجع رقماً من نتيجة جزئية. القياس النهائي على الإطار الأصلي (قاعدة 11): القناع وسيط فقط.
نصف قطر الحوف المتوقع للقيد = 5.9 ملم × px_per_mm (متوسط سكاني، قيد قبول فقط ±12% لا مقياس؛ المقياس من الملصق، ADR-09).
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from pathlib import Path

import yaml

from core.geometry.eye_target import MeasureError, find_glint
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.geometry.limbus_refine import refine_limbus
from core.perception.postprocess import IRIS
from core.quality.blink import is_blink, iris_visible_fraction

POPULATION_LIMBUS_RADIUS_MM = 5.9
_CFG = Path(__file__).resolve().parents[2] / "configs" / "pipeline_v1.yaml"


def _refine_cfg() -> dict:
    return yaml.safe_load(_CFG.read_text(encoding="utf-8"))["limbus_refine"]


def _glint_cfg() -> dict:
    return yaml.safe_load(_CFG.read_text(encoding="utf-8"))["glint_check"]


@dataclass
class EyeMeasurement:
    ok: bool
    reason: str = ""
    limbus: list | None = None            # [cx, cy, a, b, theta_deg] بالبكسل على الإطار الأصلي
    glint: list | None = None             # [x, y]
    vector_px: list | None = None         # [dx, dy] = اللمعة − مركز الحوف
    vector_mm: list | None = None
    limbus_spread_px: list | None = None   # تذبذب مركز الحوف عبر نوافذ البحث (x,y) بالبكسل: عدم يقين المركز، y أكبر عادةً حين يغطي الجفن القزحية
    quality: dict = field(default_factory=dict)


def measure_eye(gray: np.ndarray, labels: np.ndarray, px_per_mm: float) -> EyeMeasurement:
    """gray: الإطار الأصلي بتدرج الرمادي؛ labels: قناع بالحجم نفسه (0 خلفية، 1 صلبة، 2 قزحية، 3 جفن)."""
    if gray.shape != labels.shape:
        raise ValueError("labels must have the same shape as the frame")
    if px_per_mm <= 0:
        raise ValueError("px_per_mm must be positive")
    R = POPULATION_LIMBUS_RADIUS_MM * px_per_mm
    q = {"iris_visible_fraction": iris_visible_fraction(labels, R)}
    if is_blink(labels, R):
        return EyeMeasurement(False, "blink", quality={**q, "blink": True})
    q["blink"] = False
    try:
        lim0 = fit_limbus_from_labels(labels, expected_radius_px=R)
    except MeasureError as e:
        return EyeMeasurement(False, f"limbus_from_mask: {e}", quality=q)
    q["mask_arc_coverage"] = lim0.arc_coverage
    rc = _refine_cfg()
    s_px = rc["search_mm"] * px_per_mm
    fits, failed = [], 0
    for k in (1.0, 1.5, 2.0):                                          # النافذة الأساسية يجب أن تنجح؛ فشل الأوسع (تلتقط حواف الجفن/الظل) يعني عدم يقين لا رفضاً
        try:
            fits.append(refine_limbus(gray, labels, lim0, search=s_px * k, fixed_axes=True))
        except MeasureError as e:
            if k == 1.0:
                return EyeMeasurement(False, f"refine: {e}", quality=q)
            failed += 1
    q["refine_windows_failed"] = failed
    lim = fits[0]
    cs = np.array([f.center for f in fits])
    spread = np.ptp(cs, axis=0) if len(cs) > 1 else np.array([0.0, 0.0])   # (x, y) بالبكسل
    spread_mm = float(np.hypot(*spread)) / px_per_mm
    q["refine_stability_mm"] = spread_mm
    q["limbus_uncertain"] = bool(spread_mm > rc["stability_tol_mm"] or failed or len(fits) < 2)
    if spread_mm > rc["reject_spread_mm"]:
        return EyeMeasurement(False, f"refine: unstable limbus edge (center varies {spread_mm:.2f} mm across search windows)", quality=q)
    q["arc_coverage"] = lim.arc_coverage
    limbus_list = [*map(float, lim.center), *map(float, lim.axes), float(lim.angle_deg)]
    gc = _glint_cfg()
    r_lim = float(np.mean(lim.axes))
    try:                                                                # البحث ضمن المنطقة المعقولة فقط: انعكاسات الدمع على حافة الجفن (≈ 0.7 من نصف القطر) ألمع أحياناً من لمعة القرنية
        g = find_glint(gray, lim.center, gc["max_offset_frac"] * r_lim)
    except MeasureError as e:
        return EyeMeasurement(False, f"glint: {e}", limbus=limbus_list, quality=q)         # الحوف صالح: يكفي لتقدير MRD1 بديلاً
    v = [g[0] - lim.center[0], g[1] - lim.center[1]]
    q["glint_offset_frac"] = float(np.hypot(*v)) / r_lim
    if q["glint_offset_frac"] > gc["max_offset_frac"]:
        return EyeMeasurement(False, f"glint: too far from the limbus center ({q['glint_offset_frac']:.2f} of radius): not a corneal reflex", limbus=limbus_list, quality=q)
    w = max(2, int(round(gc["iris_window_frac"] * r_lim)))
    gx, gy = int(round(g[0])), int(round(g[1]))
    if not (labels[max(0, gy - w):gy + w + 1, max(0, gx - w):gx + w + 1] == IRIS).any():
        return EyeMeasurement(False, "glint: not over the iris/pupil in the mask (reflection on lid or skin)", limbus=limbus_list, quality=q)
    return EyeMeasurement(True, "", [*map(float, lim.center), *map(float, lim.axes), float(lim.angle_deg)], [float(g[0]), float(g[1])],
                          [float(v[0]), float(v[1])], [v[0] / px_per_mm, v[1] / px_per_mm], [float(spread[0]), float(spread[1])], q)
