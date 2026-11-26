"""اتجاهات النظر التسعة (FR-15): انحراف العينين في كل اتجاه وعدم التماثل بين الاتجاهات، بدرجات المنشور.

لكل اتجاه: وسيط متجه كل عين في نافذة الخطوة (بعد إهمال بدايتها) ← دوران ثنائي البعد بمعايرة هيرشبرغ (core/geometry.hirschberg.Cal2D) بعد تدوير المتجه
بعكس ميلان الرأس ← طرح الدوران المتوقع لتثبيت الهدف (من هندسة اللوحة والمسافة وموضع كل عين) ← الانحراف بين العينين:
H = res_x(OS) − res_x(OD) (موجب = exo)، V = res_y(OS) − res_y(OD) (موجب = OD أعلى). الأخطاء المشتركة (هدف مزاح، تدوير الرأس) تتلاشى في الفرق (ADR-08).
عدم التماثل: مدى H ومدى V عبر الاتجاهات، ونمط A/V من فرق H بين صف النظر العلوي والسفلي. لا تشخيص سبب (شلل أو غيره): خارج النطاق.
قيد: المسافة إلى اللوحة تؤثر على الدوران المتوقع (خطأ 10% ≈ 1.5 درجة منشور). ميلان الرأس يدوّر متجهي العينين معاً فيتلاشى في الفرق (اختبار: < 1 درجة منشور عند 15°)
ويمكن تعويضه اختيارياً؛ أما انعطاف الرأس (yaw/pitch) فلا يُعوَّض وحدّه في pipeline_v1.yaml.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import yaml

from core.geometry.hirschberg import Cal2D

_CFG = Path(__file__).resolve().parents[2] / "configs" / "pipeline_v1.yaml"

# (الاسم، gx، gy) باتجاه الصورة: gx=+1 يمين الصورة (يسار المريض)، gy=+1 أسفل الصورة
POSITIONS = [("primary", 0, 0), ("up", 0, -1), ("down", 0, 1), ("image_right", 1, 0), ("image_left", -1, 0),
             ("up_image_right", 1, -1), ("up_image_left", -1, -1), ("down_image_right", 1, 1), ("down_image_left", -1, 1)]
UP_ROW = ("up", "up_image_right", "up_image_left")
DOWN_ROW = ("down", "down_image_right", "down_image_left")


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))["gaze9"]


def expected_rotation_pd(eye_x_mm: float, gx: int, gy: int, cfg: dict | None = None) -> tuple[float, float]:
    """الدوران (x يمين الصورة، y لأسفل) بدرجات المنشور المطلوب لعين عند eye_x_mm لتثبّت الهدف، نسبة إلى خط العين-الكاميرا."""
    cfg = cfg or load_cfg()
    D = cfg["distance_mm"]
    X = D * math.tan(math.radians(cfg["horizontal_deg"])) * gx
    Y = D * math.tan(math.radians(cfg["vertical_deg"])) * gy
    g = np.array([X - eye_x_mm, Y, -D])
    yaw_g, pitch_g = math.atan2(g[0], -g[2]), math.asin(g[1] / np.linalg.norm(g))
    yaw_c = math.atan2(-eye_x_mm, D)
    return 100.0 * math.tan(yaw_g - yaw_c), 100.0 * math.tan(pitch_g)


def _roll(v, roll_deg: float):
    """تدوير المتجه بعكس ميلان الرأس (roll بالدرجة، موجب = دوران عقارب الساعة في الصورة)."""
    a = math.radians(-roll_deg)
    return (v[0] * math.cos(a) - v[1] * math.sin(a), v[0] * math.sin(a) + v[1] * math.cos(a))


def window_vectors(t_s, vec_od_mm, vec_os_mm, steps: list[dict], fps: float, cfg: dict | None = None) -> dict:
    """وسيط متجه كل عين لكل اتجاه من نافذة خطوته (بعد settle_s). steps: [{'name','t_start_s','t_end_s'}]. يرجع {name: {'OD':(vx,vy)|None,'OS':...}}."""
    cfg = cfg or load_cfg()
    t = np.asarray(t_s, float)
    out = {}
    for st in steps:
        sel = (t >= st["t_start_s"] + cfg["settle_s"]) & (t < st["t_end_s"])
        row = {}
        for eye, v in (("OD", vec_od_mm), ("OS", vec_os_mm)):
            seg = np.asarray(v, float)[sel]
            seg = seg[~np.isnan(seg).any(1)]
            row[eye] = None if len(seg) < cfg["min_valid_frames"] else tuple(np.median(seg, 0))
        out[st["name"]] = row
    return out


def deviation_by_position(vectors: dict, cal: dict[str, Cal2D], px_per_mm: float, sigma_px: float, eye_x_mm: float = 31.0,
                          roll_deg: dict | float = 0.0, cfg: dict | None = None) -> dict:
    """لكل اتجاه فيه العينان: {H, V, u (عدم يقين)} بدرجات المنشور. roll_deg عدد أو {اسم الاتجاه: roll}."""
    if px_per_mm <= 0 or sigma_px < 0:
        raise ValueError("px_per_mm must be positive and sigma_px non-negative")
    cfg = cfg or load_cfg()
    out = {}
    for name, gx, gy in POSITIONS:
        row = vectors.get(name)
        if not row or row.get("OD") is None or row.get("OS") is None:
            continue
        roll = roll_deg.get(name, 0.0) if isinstance(roll_deg, dict) else roll_deg
        rot, exp = {}, {}
        for eye, ex in (("OD", -eye_x_mm), ("OS", eye_x_mm)):
            vx, vy = _roll(row[eye], roll)
            rx, ry = cal[eye].rot(vx, vy)
            ex_, ey_ = expected_rotation_pd(ex, gx, gy, cfg)
            rot[eye], exp[eye] = (rx - ex_, ry - ey_), None
        u1 = 19.0 * sigma_px / px_per_mm                                       # ≈ 19 درجة منشور لكل ملم (هيرشبرغ المعايَر)
        out[name] = {"H": rot["OS"][0] - rot["OD"][0], "V": rot["OS"][1] - rot["OD"][1], "u": math.hypot(u1, u1)}
    return out


def asymmetry(dev: dict) -> dict:
    """مدى H ومدى V عبر الاتجاهات المتاحة، ونمط A/V من فرق صفي النظر العلوي والسفلي."""
    if not dev:
        return {}
    H = {k: v["H"] for k, v in dev.items()}; V = {k: v["V"] for k, v in dev.items()}
    res = {"range_h_pd": max(H.values()) - min(H.values()), "range_v_pd": max(V.values()) - min(V.values()),
           "h_max_at": max(H, key=H.get), "h_min_at": min(H, key=H.get), "v_max_at": max(V, key=V.get), "v_min_at": min(V, key=V.get),
           "max_abs_h_pd": max(abs(x) for x in H.values()), "max_abs_v_pd": max(abs(x) for x in V.values())}
    up, down = [H[k] for k in UP_ROW if k in H], [H[k] for k in DOWN_ROW if k in H]
    res["up_minus_down_h_pd"] = (float(np.mean(up)) - float(np.mean(down))) if up and down else None
    return res
