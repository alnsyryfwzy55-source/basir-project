"""فحص صورة واحدة بعد التقاطها بدقتها الكاملة (FR-04، ADR-34): هل تصلح مدخلاً للقياس؟

النموذج نفسه (القناع) والمعالجة نفسها المستعملة في القياس، فلا اختلاف بين «مقبولة» و«قابلة للقياس» (قاعدة 12).
القرار عند الشك رفض بسبب مكتوب (قاعدة 16). لا يُرفض النظر المنحرف ولا الجفن المنخفض: هما الإشارة المرضية (ADR-33 بند 7).
أسباب الرفض: unreadable, no_eyes, one_eye, eyes_cut, low_res, tilt, eyes_closed, no_glint, blur, dark, burnt.
"""
from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np
import yaml

from core.decision import gaze_deviation
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.modules.eye_frame import POPULATION_LIMBUS_RADIUS_MM, measure_eye

CFG_PATH = Path(__file__).resolve().parents[2] / "configs" / "platform_quality_v1.yaml"
REASONS_AR = {
    "unreadable": "تعذّر فتح الصورة", "no_eyes": "لم أجد العينين", "one_eye": "عين واحدة فقط ظاهرة", "eyes_cut": "العينان مقطوعتان من حافة الإطار",
    "low_res": "الصورة بعيدة أو منخفضة الدقة، قرّب الهاتف", "tilt": "الهاتف أو الرأس مائل", "eyes_closed": "إحدى العينين مغمضة",
    "no_glint": "انعكاس الفلاش غير ظاهر، شغّل الفلاش", "blur": "الصورة غير حادة، ثبّت الهاتف", "dark": "الإضاءة ضعيفة", "burnt": "الإضاءة محروقة",
}
_LOCKS_GUARD = threading.Lock()
CHECK_LONG_SIDE = 2560                                                            # الفحص على نسخة مصغّرة بهذا الطول الأطول؛ القياس النهائي يبقى على الأصل (قاعدة 11)


def _lock_of(seg) -> threading.Lock:
    """cv2.dnn ليست آمنة للخيوط المتعددة: قفل لكل نسخة مقسِّم، فتتوازى النسخ المختلفة."""
    with _LOCKS_GUARD:
        lk = getattr(seg, "_basir_lock", None)
        if lk is None:
            lk = threading.Lock()
            try:
                seg._basir_lock = lk
            except AttributeError:
                pass
        return lk


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CFG_PATH).read_text(encoding="utf-8"))


@dataclass
class ShotVerdict:
    accepted: bool
    tier: str | None = None
    reasons: list[str] = field(default_factory=list)
    metrics: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"accepted": self.accepted, "tier": self.tier, "reasons": self.reasons, "metrics": self.metrics}


def decode(data: bytes) -> np.ndarray | None:
    arr = np.frombuffer(data, np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)                                    # يطبّق اتجاه EXIF
    return img if img is not None and img.size else None


def normalized_sharpness(gray: np.ndarray, cx: float, cy: float, r: float, norm_r: float) -> float:
    """تباين لابلاس على نافذة حول القزحية بعد تطبيع حجمها: مستقل عن الدقة المطلقة."""
    R = max(r, 4.0)
    x0, x1, y0, y1 = int(max(cx - 2 * R, 0)), int(min(cx + 2 * R, gray.shape[1])), int(max(cy - 1.6 * R, 0)), int(min(cy + 1.6 * R, gray.shape[0]))
    crop = gray[y0:y1, x0:x1]
    if crop.size < 100:
        return 0.0
    k = norm_r / R
    crop = cv2.resize(crop, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    return float(cv2.Laplacian(crop, cv2.CV_64F).var())


def _eye(seg, patch: np.ndarray, x0: int, cfg: dict) -> dict:
    gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    with _lock_of(seg):
        lab = seg.labels(patch)
    out: dict = {"found": False}
    try:
        lim = fit_limbus_from_labels(lab)
    except Exception as e:                                                        # لا حوف ← لا عين صالحة
        out["reason"] = f"limbus: {e}"
        out["edge"] = gaze_deviation.iris_edge_stats(lab)                          # قد تكون قزحية مائلة عند الزاوية (إشارة مرضية لا عيب تقني، ADR-52)
        return out
    ra = float(np.mean(lim.axes))
    ppm = ra / POPULATION_LIMBUS_RADIUS_MM
    h, w = gray.shape
    m = cfg["geometry"]["edge_margin_px"]
    cx, cy = lim.center
    a, b = lim.axes
    out.update(found=True, center=[cx + x0, cy], radius_px=ra, px_per_mm=ppm,
               cut=bool(cx - a < m or cx + a > w - m or cy - b < m or cy + b > h - m))
    luma_eye = float(np.mean(gray[int(max(cy - ra, 0)):int(min(cy + ra, h)), int(max(cx - 1.8 * ra, 0)):int(min(cx + 1.8 * ra, w))]))
    out["luma"] = luma_eye
    out["_disc"] = (cx, cy, ra)
    out["sharpness"] = normalized_sharpness(gray, cx, cy, ra, cfg["sharpness"]["norm_iris_radius_px"])
    try:
        mm = measure_eye(gray, lab, ppm)
        out["measure_ok"], out["measure_reason"] = mm.ok, mm.reason
        out["glint"] = mm.glint is not None
        gl = mm.glint
        out["blink"] = bool(mm.quality.get("blink"))
    except Exception as e:                                                        # فشل القياس ليس فشل التقاط، لكنه يُسجَّل
        out["measure_ok"], out["measure_reason"], out["glint"], out["blink"] = False, str(e)[:80], False, False
        gl = None
    yy, xx = np.ogrid[:h, :w]                                                     # الإحراق المهم ما يطمس القزحية والحوف، لا لمعة الفلاش نفسها ولا لمعان الجلد حولها
    disc = (xx - cx) ** 2 + (yy - cy) ** 2 <= (1.3 * ra) ** 2
    if gl is not None:
        disc &= (xx - gl[0]) ** 2 + (yy - gl[1]) ** 2 > (0.45 * ra) ** 2
    out["burnt"] = float(np.mean(gray[disc] >= 250)) if disc.any() else 0.0
    out.pop("_disc", None)
    return out


def check_shot(img: np.ndarray | None, seg, cfg: dict | None = None, require_glint: bool | None = None) -> ShotVerdict:
    cfg = cfg or load_cfg()
    if img is None:
        return ShotVerdict(False, None, ["unreadable"])
    H, W = img.shape[:2]
    req_glint = cfg["require_glint_default"] if require_glint is None else require_glint
    k = min(1.0, CHECK_LONG_SIDE / max(H, W))                                      # الحجم الأصلي يُبلَّغ، والفحص على نسخة أصغر (أسرع 2 إلى 3 مرات)
    small = cv2.resize(img, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1.0 else img
    sH, sW = small.shape[:2]
    eyes = {"image_left_eye": _eye(seg, small[:, : sW // 2], 0, cfg), "image_right_eye": _eye(seg, small[:, sW // 2:], sW // 2, cfg)}
    for e in eyes.values():                                                        # نعيد القيم إلى مقياس الصورة الأصلية
        if e["found"]:
            e["px_per_mm"] /= k
            e["radius_px"] /= k
            e["center"] = [e["center"][0] / k, e["center"][1] / k]
    found = [e for e in eyes.values() if e["found"]]
    m: dict = {"size": [W, H], "eyes": eyes, "config": cfg["version"]}
    reasons: list[str] = []
    if not found:
        reasons.append("no_eyes")
        return ShotVerdict(False, None, reasons, m)
    if len(found) == 1:
        other = next(e for e in eyes.values() if not e["found"])
        ref = math.pi * (found[0]["radius_px"] * k) ** 2                           # مساحة قزحية العين الموجودة بمقياس الصورة المصغَّرة
        if gaze_deviation.at_canthus(other.get("edge") or {}, ref, gaze_deviation.load_cfg()):
            m["iris_at_canthus"] = next(n for n, e in eyes.items() if not e["found"])    # ميل شديد: تُقبل الصورة وتُحال في القرار
        else:
            reasons.append("one_eye")
    if any(e["cut"] for e in found):
        reasons.append("eyes_cut")
    ppm = min(e["px_per_mm"] for e in found)
    m["px_per_mm"] = ppm
    rs, ex, sh, ge = cfg["resolution"], cfg["exposure"], cfg["sharpness"], cfg["geometry"]
    tier = "A" if ppm >= rs["min_px_per_mm_a"] else "B" if ppm >= rs["min_px_per_mm_b"] else None
    if tier is None or max(W, H) < rs["min_long_side_px"]:
        reasons.append("low_res")
    m["tier"] = tier
    luma = float(np.mean([e["luma"] for e in found]))
    m["luma"] = luma
    if luma < ex["luma_min"]:
        reasons.append("dark")
    if max(e["burnt"] for e in found) > ex["burnt_max"] or luma > ex["luma_max"]:
        reasons.append("burnt")
    m["sharpness"] = min(e["sharpness"] for e in found)
    if m["sharpness"] < sh["min"]:
        reasons.append("blur")
    if len(found) == 2:
        (x1, y1), (x2, y2) = found[0]["center"], found[1]["center"]
        roll = abs(math.degrees(math.atan2(y2 - y1, x2 - x1)))
        m["roll_deg"] = min(roll, 180 - roll)
        if m["roll_deg"] > ge["roll_max_deg"]:
            reasons.append("tilt")
    shut = [k for k, e in eyes.items() if e["found"] and e.get("blink")]
    if shut:
        m["eye_closed"] = shut                                                       # عين واحدة مغلقة/شبه مغلقة إشارة مرضية (تدلٍ شديد) لا عيب تقني: لا رفض (ADR-46)
    if len(found) == 2 and len(shut) == 2:
        reasons.append("eyes_closed")                                                # رمشة: العينان معاً
    if req_glint and any(not e.get("glint") for e in found if not e.get("blink")) and "eyes_closed" not in reasons:
        reasons.append("no_glint")
    reasons = list(dict.fromkeys(reasons))
    return ShotVerdict(not reasons, None if "low_res" in reasons else tier, reasons, m)


def live_check(img: np.ndarray, seg, full_width_px: float, cfg: dict | None = None, require_glint: bool = True) -> dict:
    """تقدير سريع للمعاينة الحية على إطار مصغّر: لا يقبل ولا يرفض، يُرشد فقط. القبول النهائي لـ check_shot على الصورة الكاملة.

    checks: قائمة معايير (مثل تطبيق التصوير): eyes عينان ظاهرتان، distance الدقة، centered داخل الإطار، tilt استقامة، light إضاءة، open انفتاح، glint لمعة الفلاش.
    """
    cfg = cfg or load_cfg()
    H, W = img.shape[:2]
    k = full_width_px / W if W else 1.0
    eyes = [_eye(seg, img[:, : W // 2], 0, cfg), _eye(seg, img[:, W // 2:], W // 2, cfg)]
    found = [e for e in eyes if e["found"]]
    hints: list[str] = []
    checks: dict = {"eyes": len(found) == 2, "distance": None, "centered": None, "tilt": None, "light": None, "open": None, "glint": None}
    out: dict = {"eyes": len(found), "hints": hints, "checks": checks}
    if not found:
        hints.append("no_eyes")
        return out
    if len(found) == 1:
        other = next(e for e in eyes if not e["found"])
        ref = math.pi * found[0]["radius_px"] ** 2
        if not gaze_deviation.at_canthus(other.get("edge") or {}, ref, gaze_deviation.load_cfg()):
            hints.append("one_eye")
    ppm = min(e["px_per_mm"] for e in found) * k
    out["px_per_mm_est"] = round(ppm, 1)
    checks["distance"] = ppm >= cfg["resolution"]["min_px_per_mm_a"]
    if not checks["distance"]:
        hints.append("low_res")
    checks["centered"] = not any(e["cut"] for e in found)
    if not checks["centered"]:
        hints.append("eyes_cut")
    luma = float(np.mean([e["luma"] for e in found]))
    dark = luma < cfg["exposure"]["luma_min"]
    burnt = luma > cfg["exposure"]["luma_max"] or max(e["burnt"] for e in found) > cfg["exposure"]["burnt_max"]
    checks["light"] = not (dark or burnt)
    if dark:
        hints.append("dark")
    if burnt:
        hints.append("burnt")
    if len(found) == 2:
        (x1, y1), (x2, y2) = found[0]["center"], found[1]["center"]
        roll = abs(math.degrees(math.atan2(y2 - y1, x2 - x1)))
        checks["tilt"] = min(roll, 180 - roll) <= cfg["geometry"]["roll_max_deg"]
        if not checks["tilt"]:
            hints.append("tilt")
        out["boxes"] = [[e["center"][0] / W, e["center"][1] / H, e["radius_px"] / W] for e in found]
    blink = len(found) == 2 and all(e.get("blink") for e in found)                    # رمشة العينين معاً فقط؛ عين واحدة شبه مغلقة قد تكون تدلياً (ADR-46)
    checks["open"] = not blink
    if blink:
        hints.append("eyes_closed")
    if require_glint:
        open_eyes = [e for e in found if not e.get("blink")]
        checks["glint"] = not any(not e.get("glint") for e in open_eyes) and not blink
        if not checks["glint"] and not blink:
            hints.append("no_glint")
    out["ready"] = not hints
    return out
