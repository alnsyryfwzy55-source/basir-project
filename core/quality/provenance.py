"""أصل الصورة بالخصائص (ADR-48): قارئ EXIF صغير بلا اعتماد خارجي (يعمل داخل APK)، وحكم «لقطة كاميرا غير معدَّلة».

لا يُثبت الأصالة قطعياً (EXIF قابل للتزوير)؛ يرفع الحاجز فقط، والنتيجة «تقديرية» في تقرير الدليل.
"""
from __future__ import annotations

import datetime as _dt
import struct

_TYPES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}


def _tiff(buf: bytes) -> dict:
    if len(buf) < 8 or buf[:2] not in (b"II", b"MM"):
        return {}
    e = "<" if buf[:2] == b"II" else ">"
    out: dict = {}

    def ifd(off: int, depth: int = 0):
        if off + 2 > len(buf) or depth > 2:
            return
        n = struct.unpack_from(e + "H", buf, off)[0]
        for i in range(min(n, 200)):
            o = off + 2 + 12 * i
            if o + 12 > len(buf):
                return
            tag, typ, cnt = struct.unpack_from(e + "HHI", buf, o)
            size = _TYPES.get(typ, 1) * cnt
            vo = o + 8 if size <= 4 else struct.unpack_from(e + "I", buf, o + 8)[0]
            if vo + size > len(buf):
                continue
            if typ == 2:
                val = buf[vo:vo + cnt].split(b"\0")[0].decode("latin-1", "replace").strip()
            elif typ == 3:
                val = struct.unpack_from(e + "H", buf, vo)[0]
            elif typ == 4:
                val = struct.unpack_from(e + "I", buf, vo)[0]
            elif typ == 5:
                a, b = struct.unpack_from(e + "II", buf, vo)
                val = a / b if b else None
            else:
                continue
            out[tag] = val
            if tag == 0x8769 and isinstance(val, int):
                ifd(val, depth + 1)
    ifd(struct.unpack_from(e + "I", buf, 4)[0])
    return out


def read_exif(data: bytes) -> dict:
    """يقرأ حقول EXIF المهمة من JPEG؛ قاموس فارغ إن لم توجد (PNG أو لقطة شاشة أو بيانات مجرَّدة)."""
    if data[:2] != b"\xff\xd8":
        return {}
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            break
        m = data[i + 1]
        if m in (0xD9, 0xDA):
            break
        ln = struct.unpack_from(">H", data, i + 2)[0]
        if m == 0xE1 and data[i + 4:i + 10] == b"Exif\0\0":
            t = _tiff(data[i + 10:i + 2 + ln])
            return {"make": t.get(0x010F), "model": t.get(0x0110), "software": t.get(0x0131), "exposure_time": t.get(0x829A), "iso": t.get(0x8827),
                    "datetime_original": t.get(0x9003), "flash": t.get(0x9209), "px_x": t.get(0xA002), "px_y": t.get(0xA003)}
        i += 2 + ln
    return {}


def evaluate(ex: dict, width: int, height: int, cfg: dict, now: _dt.datetime | None = None) -> dict:
    """يحكم على حقول EXIF (من الملف أو من الأصل قبل القص في الواجهة) مع بُعدي الصورة الأصلية الفعليين."""
    reasons: list[str] = []
    for f in cfg["require_fields"]:
        if not ex.get(f):
            reasons.append(f"ينقص {f}")
    sw = (ex.get("software") or "").lower()
    if any(k in sw for k in cfg["editing_software_keywords"]):
        reasons.append("مرّت ببرنامج تعديل أو تطبيق مراسلة")
    if cfg.get("dims_must_match_exif") and ex.get("px_x") and ex.get("px_y"):
        tol = cfg["dims_tolerance_px"]
        if not ((abs(ex["px_x"] - width) <= tol and abs(ex["px_y"] - height) <= tol) or (abs(ex["px_x"] - height) <= tol and abs(ex["px_y"] - width) <= tol)):
            reasons.append("البعدان لا يطابقان الأصل (قص أو تصغير)")
    dt = ex.get("datetime_original")
    if dt:
        try:
            d = _dt.datetime.strptime(dt, "%Y:%m:%d %H:%M:%S")
            if ((now or _dt.datetime.now()) - d).days > cfg["max_age_days"]:
                reasons.append("لقطة قديمة")
        except ValueError:
            reasons.append("تاريخ غير مفهوم")
    return {"verified": not reasons, "reasons": reasons, "exif": {k: v for k, v in ex.items() if k in ("make", "model", "flash")}}


def check(data: bytes, width: int, height: int, cfg: dict, now: _dt.datetime | None = None) -> dict:
    """{verified, reasons, exif}: verified=True تعني لقطة كاميرا ببيانات كاملة لم تُقص ولم تمر ببرنامج تعديل."""
    return evaluate(read_exif(data), width, height, cfg, now)
