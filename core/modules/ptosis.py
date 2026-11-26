"""قياس MRD1 وMRD2 وارتفاع شق الجفن (FR-12) من خريطة الفئات ولمعة القرنية.

MRD1 = المسافة العمودية من اللمعة (منعكس الضوء القرني) إلى حافة الجفن العلوي؛ MRD2 = إلى حافة الجفن السفلي؛ الشق = المجموع.
حافة الجفن = أول بكسل خارج فتحة العين (صلبة/قزحية) صعوداً ونزولاً من اللمعة، بوسيط عدة أعمدة حولها (يقاوم رمشاً منفرداً).
لا يخمّن: لمعة داخل الجفن (تدلٍّ شديد) أو حافة غير موجودة أو أعمدة متضاربة ← ok=False بسبب مكتوب (غير حاسم).
حدّ الدقة: دقة بكسل القناع (±0.5 بكسل). مسودة بلا معايرة سريرية؛ لا عتبات قرار هنا (FR-17 لاحقاً).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from pathlib import Path

import numpy as np
import yaml

OPEN_LABELS = (1, 2)            # صلبة، قزحية+حدقة: داخل فتحة العين
HALF_WIDTH = 3                  # أعمدة على كل جانب من عمود اللمعة
MAX_SPREAD_PX_FRAC = 0.04       # أقصى تشتت بين الأعمدة كنسبة من الشق المقاس (تضارب ← رفض)


@dataclass
class LidMeasurement:
    ok: bool
    reason: str = ""
    mrd1_px: float | None = None
    mrd2_px: float | None = None
    mrd1_mm: float | None = None
    mrd2_mm: float | None = None
    fissure_mm: float | None = None
    upper_margin_y: float | None = None
    lower_margin_y: float | None = None
    proxy: bool = False             # True: MRD1 مقدَّر من مركز الحوف لأن اللمعة غائبة/مغطاة (أقل دقة)
    quality: dict = field(default_factory=dict)


def _margins(is_open: np.ndarray, x: int, y: int):
    col = is_open[:, x]
    up = y
    while up > 0 and col[up - 1]:
        up -= 1
    dn = y
    while dn < col.shape[0] - 1 and col[dn + 1]:
        dn += 1
    # حافة نصف بكسل: بين آخر بكسل مفتوح وأول بكسل مغلق
    top = up - 0.5 if up > 0 else None
    bot = dn + 0.5 if dn < col.shape[0] - 1 else None
    return top, bot


def measure_lids(labels: np.ndarray, glint_xy, px_per_mm: float) -> LidMeasurement:
    if px_per_mm <= 0:
        raise ValueError("px_per_mm must be positive")
    h, w = labels.shape
    gx, gy = float(glint_xy[0]), float(glint_xy[1])
    xi, yi = int(round(gx)), int(round(gy))
    if not (0 <= xi < w and 0 <= yi < h):
        return LidMeasurement(False, "glint_outside_frame")
    is_open = np.isin(labels, OPEN_LABELS)
    if not is_open[yi, xi]:
        return LidMeasurement(False, "glint_not_in_eye_opening (severe ptosis or bad mask)")
    tops, bots = [], []
    for x in range(max(0, xi - HALF_WIDTH), min(w, xi + HALF_WIDTH + 1)):
        if not is_open[yi, x]:
            continue
        t, b = _margins(is_open, x, yi)
        if t is None or b is None:
            return LidMeasurement(False, "margin_touches_frame_edge")
        tops.append(t); bots.append(b)
    if len(tops) < HALF_WIDTH + 1:
        return LidMeasurement(False, "too_few_valid_columns")
    t, b = float(np.median(tops)), float(np.median(bots))
    spread = max(np.ptp(tops), np.ptp(bots))
    q = {"columns": len(tops), "spread_px": float(spread)}
    if spread > MAX_SPREAD_PX_FRAC * (b - t) + 1.0:
        return LidMeasurement(False, "inconsistent_margin_across_columns", quality=q)
    return LidMeasurement(True, "", gy - t, b - gy, (gy - t) / px_per_mm, (b - gy) / px_per_mm, (b - t) / px_per_mm, t, b, quality=q)


def measure_lids_from_limbus(labels: np.ndarray, limbus, px_per_mm: float) -> LidMeasurement:
    """MRD1 بديل حين تغيب اللمعة (جفن يغطي مركز القرنية في تدلٍّ شديد): المسافة من **مركز الحوف** إلى حافة الجفن العلوي، وسالبة إن كانت
    الحافة تحت المركز. تحيّز مقارنة باللمعة ≤ نحو 0.5 ملم (إزاحة اللمعة عن مركز الحوف)، ويُضاف لعدم اليقين في القرار. لا يُنتج MRD2 ولا الشق."""
    if px_per_mm <= 0:
        raise ValueError("px_per_mm must be positive")
    cx, cy = float(limbus[0]), float(limbus[1])
    h, w = labels.shape
    xi = int(round(cx))
    if not (0 <= xi < w and 0 <= int(round(cy)) < h):
        return LidMeasurement(False, "limbus_outside_frame", proxy=True)
    is_open = np.isin(labels, OPEN_LABELS)
    tops = []
    for x in range(max(0, xi - HALF_WIDTH), min(w, xi + HALF_WIDTH + 1)):
        col = is_open[:, x]
        ys = np.where(col)[0]
        if ys.size == 0:
            continue
        starts = ys[np.r_[True, np.diff(ys) > 1]]                       # بدايات مقاطع فتحة العين في العمود
        ends = ys[np.r_[np.diff(ys) > 1, True]]
        k = int(np.argmin(np.where((starts <= cy) & (cy <= ends), 0, np.minimum(abs(starts - cy), abs(ends - cy)))))
        if starts[k] == 0:
            return LidMeasurement(False, "margin_touches_frame_edge", proxy=True)
        tops.append(starts[k] - 0.5)
    if len(tops) < HALF_WIDTH + 1:
        return LidMeasurement(False, "too_few_valid_columns", proxy=True)
    t = float(np.median(tops))
    if np.ptp(tops) > 1.0 + 0.04 * 2 * abs(cy - t):
        return LidMeasurement(False, "inconsistent_margin_across_columns", proxy=True, quality={"spread_px": float(np.ptp(tops))})
    return LidMeasurement(True, "", mrd1_px=cy - t, mrd1_mm=(cy - t) / px_per_mm, upper_margin_y=t, proxy=True,
                          quality={"columns": len(tops), "spread_px": float(np.ptp(tops))})


def measure_lids_relaxed(labels: np.ndarray, px_per_mm: float) -> LidMeasurement:
    """تدلٍّ شديد: قوس الحوف المرئي قصير فتفشل المطابقة المعتادة. بنصف قطر معروف من المقياس المشترك (قطر القزحية السكاني أو الملصق)
    يكفي قوس أقصر لمركز الحوف، ثم MRD1 بديلاً (proxy=True). لا يُستعمل مع الرمش، ولا ينتج لمعة ولا متجه حول."""
    from core.geometry.limbus_mask import fit_limbus_from_labels
    from core.geometry.eye_target import MeasureError
    from core.quality.blink import is_blink
    r_px = 5.9 * px_per_mm                                                      # POPULATION_LIMBUS_RADIUS_MM (قيد قبول لا مقياس)
    if is_blink(labels, r_px):
        return LidMeasurement(False, "blink", proxy=True)
    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "configs" / "pipeline_v1.yaml").read_text(encoding="utf-8"))["ptosis_proxy"]
    try:
        lim = fit_limbus_from_labels(labels, expected_radius_px=r_px, min_arc=cfg["min_arc"])
    except MeasureError as e:
        return LidMeasurement(False, f"limbus_relaxed: {e}", proxy=True)
    m = measure_lids_from_limbus(labels, [*lim.center, *lim.axes, lim.angle_deg], px_per_mm)
    m.quality["relaxed_arc_coverage"] = float(lim.arc_coverage)
    return m
