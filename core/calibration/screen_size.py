"""حجم الشاشة الفيزيائي دون بطاقة ولا شريط (ADR-36): من EDID الذي تخزّنه الشاشة نفسها، أو من قطرها بالبوصة.

EDID يتضمن أبعاد الصورة بالملم في أول واصف توقيت (دقة نحو 1 ملم، أي أقل من 0.5%) وإلا بالسنتمتر في الترويسة (دقة نحو 3%).
تقرأه المنصة من نظام التشغيل على الحاسوب نفسه فقط (لينكس: /sys/class/drm، ويندوز: السجل). لا يُقرأ إلا إن طابقت دقته الأصلية دقة شاشة المتصفح.
بلا قراءة تلقائية ← قطر الشاشة بالبوصة (بكسل مربع، خطأ نحو 1 إلى 2%)، والبطاقة البنكية خيار متقدم في صفحة الاختبار.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

PPM_RANGE = (1.0, 30.0)
WIDTH_MM_RANGE = (100.0, 1200.0)


def parse_edid(blob: bytes) -> dict | None:
    """يرجع {width_mm, height_mm, native_px, source} أو None إن لم تكن بيانات EDID صالحة."""
    if len(blob) < 128 or blob[:8] != b"\x00\xff\xff\xff\xff\xff\xff\x00" or sum(blob[:128]) % 256 != 0:
        return None
    d = blob[54:72]                                                              # أول واصف توقيت تفصيلي (الدقة الأصلية)
    if d[0] or d[1]:                                                             # ساعة بكسل غير صفرية ← واصف توقيت لا نصي
        w_px, h_px = d[2] | ((d[4] & 0xF0) << 4), d[5] | ((d[7] & 0xF0) << 4)
        w_mm, h_mm = d[12] | ((d[14] & 0xF0) << 4), d[13] | ((d[14] & 0x0F) << 8)
        if w_px and h_px and WIDTH_MM_RANGE[0] <= w_mm <= WIDTH_MM_RANGE[1] and h_mm > 0:
            return {"width_mm": float(w_mm), "height_mm": float(h_mm), "native_px": (w_px, h_px), "source": "edid_mm"}
    w_cm, h_cm = blob[21], blob[22]                                              # احتياطي: بالسنتمتر (دقة نحو 3%)
    if (d[0] or d[1]) and w_cm and h_cm and WIDTH_MM_RANGE[0] <= w_cm * 10 <= WIDTH_MM_RANGE[1]:
        w_px, h_px = d[2] | ((d[4] & 0xF0) << 4), d[5] | ((d[7] & 0xF0) << 4)
        if w_px and h_px:
            return {"width_mm": w_cm * 10.0, "height_mm": h_cm * 10.0, "native_px": (w_px, h_px), "source": "edid_cm"}
    return None


def read_edids() -> list[dict]:
    """كل شاشات النظام المتصلة (قائمة قد تكون فارغة: ماك أو سحابة أو شاشة افتراضية)."""
    blobs: list[bytes] = []
    try:
        if sys.platform.startswith("linux"):
            for p in sorted(Path("/sys/class/drm").glob("card*-*/edid")):
                if p.stat().st_size:
                    blobs.append(p.read_bytes())
        elif sys.platform == "win32":
            import winreg                                                        # noqa: PLC0415
            root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Enum\DISPLAY")
            for i in range(winreg.QueryInfoKey(root)[0]):
                model = winreg.OpenKey(root, winreg.EnumKey(root, i))
                for j in range(winreg.QueryInfoKey(model)[0]):
                    try:
                        blobs.append(winreg.QueryValueEx(winreg.OpenKey(model, winreg.EnumKey(model, j) + r"\Device Parameters"), "EDID")[0])
                    except OSError:
                        continue
    except OSError:
        return []
    return [e for e in (parse_edid(b) for b in blobs) if e]


def pick(edids: list[dict], screen_w_px: int, screen_h_px: int) -> dict | None:
    """الشاشة المطابقة لدقة شاشة المتصفح الفعلية (بكسل جهاز). غموض (شاشتان بدقة واحدة وحجمين مختلفين) ← None."""
    hits = [e for e in edids if tuple(e["native_px"]) in ((screen_w_px, screen_h_px), (screen_h_px, screen_w_px))]
    if not hits or max(e["width_mm"] for e in hits) - min(e["width_mm"] for e in hits) > 3:
        return None
    e = hits[0]
    return {**e, "px_per_mm": e["native_px"][0] / e["width_mm"], "diag_in": math.hypot(e["width_mm"], e["height_mm"]) / 25.4}   # حجم البكسل واحد في الاتجاهين، ولو دُوّرت الشاشة


def px_per_mm_from_diagonal(diag_in: float, w_px: float, h_px: float) -> float:
    """بكسل/ملم من قطر الشاشة بالبوصة ودقتها (بكسل مربع)."""
    if not (5.0 <= diag_in <= 90.0) or w_px <= 0 or h_px <= 0:
        raise ValueError("diagonal must be between 5 and 90 inches")
    ppm = math.hypot(w_px, h_px) / (diag_in * 25.4)
    if not (PPM_RANGE[0] <= ppm <= PPM_RANGE[1]):
        raise ValueError("implausible screen scale")
    return ppm
