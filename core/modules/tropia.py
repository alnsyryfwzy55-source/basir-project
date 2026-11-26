"""الانحراف الأفقي والعمودي بدرجات المنشور من متجهي العينين (FR-13): مقارنة العينين في الإطار نفسه (ADR-08).

كل عين: دوران x وy بدرجات المنشور من متجهها بالمعايرة (core/geometry/hirschberg). العين التي تثبّت على الكاميرا دورانها صفر.
الأفقي: H = rot_x(OS) − rot_x(OD) (موجب = حول خارجي exo، سالب = داخلي eso)؛ أي مجموع نقص تقارب العينين. الخطأ المشترك (هدف التثبيت غير
مركزي) يتلاشى في H لأن العينين تدوران معاً في اتجاه واحد في الصورة. العمودي: V = rot_y(OS) − rot_y(OD) (موجب = OD أعلى).
تنبيه جوهري: انحراف متماثل في العينين (كل منهما يتقارب أقل بالمقدار نفسه) يطابق نظراً إلى هدف أبعد من العدسة (IPD÷المسافة ≈ 15 درجة منشور عند
40 سم) فلا يُفرَّق عنه من إطار واحد؛ لذلك يُعاد حصة كل عين `carry` لتمييز الأحادي (حول حقيقي محتمل).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from core.geometry.hirschberg import EyeCal


@dataclass(frozen=True)
class Deviation:
    horizontal_pd: float          # موجب = exo
    vertical_pd: float            # موجب = OD hyper (OD أعلى)
    nasal_pd: dict                # دوران كل عين نحو الأنف بالنسبة للكاميرا (موجب = تقارب)
    carry: float                  # حصة العين الأكبر انحرافاً من المجموع (0.5 متماثل، 1 أحادي)
    deviating_eye: str            # العين الأكثر انحرافاً أفقياً
    h_u_pd: float
    v_u_pd: float


def measure_deviation(vec_od_mm, vec_os_mm, cal_od: EyeCal, cal_os: EyeCal, px_per_mm: float, sigma_px: float, sigma_y_px: float | None = None) -> Deviation:
    if px_per_mm <= 0 or sigma_px < 0:
        raise ValueError("px_per_mm must be positive and sigma_px non-negative")
    (xo, yo), (xs, ys) = vec_od_mm, vec_os_mm
    rx_od, rx_os = cal_od.x.pd(xo), cal_os.x.pd(xs)
    ry_od, ry_os = cal_od.y.pd(yo), cal_os.y.pd(ys)
    nasal = {"OD": rx_od, "OS": -rx_os}                      # أنف OD نحو يمين الصورة، وأنف OS نحو يسارها
    h, v = rx_os - rx_od, ry_os - ry_od
    tot = abs(nasal["OD"]) + abs(nasal["OS"])
    carry = 0.5 if tot == 0 else max(abs(nasal["OD"]), abs(nasal["OS"])) / tot
    u = sigma_px / px_per_mm
    uy = (sigma_px if sigma_y_px is None else sigma_y_px) / px_per_mm               # الرأسي أضعف حين يغطي الجفن القزحية: عدم يقين مركز الحوف الرأسي
    hu = math.hypot(abs(cal_od.x.slope(xo)) * u, abs(cal_os.x.slope(xs)) * u)
    vu = math.hypot(abs(cal_od.y.slope(yo)) * uy, abs(cal_os.y.slope(ys)) * uy)
    return Deviation(h, v, nasal, carry, max(nasal, key=lambda k: abs(nasal[k])), hu, vu)
