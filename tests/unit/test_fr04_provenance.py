"""FR-04/ADR-48: صورة المعرض تدخل القرار بخصائصها لا بمصدرها، والمعدَّلة أو المقصوصة أو المجرَّدة تبقى أرشيفاً."""
import datetime as dt
import struct

import cv2
import numpy as np
import yaml

from core.quality import provenance as pv
from tools.app.platform_api import is_eligible

CFG = yaml.safe_load(open("configs/provenance_v1.yaml", encoding="utf-8"))
NOW = dt.datetime(2026, 11, 26)


def _exif(size, software=None, dt_orig="2026:11:20 10:00:00", px=None, strip=False):
    """يبني JPEG حقيقياً (OpenCV) ثم يحقن مقطع EXIF يدوياً (little-endian) بلا مكتبة صور."""
    w, h = size
    ok, buf = cv2.imencode(".jpg", np.full((h, w, 3), 110, np.uint8))
    jpg = buf.tobytes()
    if strip:
        return jpg
    px = px or size
    ifd0, exif = [], []
    blob = bytearray()

    def s_(txt):
        return txt.encode() + b"\0"

    # القيم الطويلة تُخزَّن بعد الجدولين؛ نحسب الإزاحات لاحقاً
    ifd0_items = [(0x010F, 2, s_("samsung")), (0x0110, 2, s_("SM-G975F"))]
    if software:
        ifd0_items.append((0x0131, 2, s_(software)))
    exif_items = [(0x829A, 5, struct.pack("<II", 1, 100)), (0x9003, 2, s_(dt_orig)), (0xA002, 4, struct.pack("<I", px[0])), (0xA003, 4, struct.pack("<I", px[1]))]
    n0, n1 = len(ifd0_items) + 1, len(exif_items)
    ifd0_off, exif_off = 8, 8 + 2 + 12 * n0 + 4
    data_off = exif_off + 2 + 12 * n1 + 4
    out0, out1, data = bytearray(), bytearray(), bytearray()

    def entry(out, tag, typ, val):
        cnt = len(val) // {2: 1, 4: 4, 5: 8}[typ]
        if len(val) <= 4:
            out += struct.pack("<HHI", tag, typ, cnt) + val.ljust(4, b"\0")
        else:
            out += struct.pack("<HHII", tag, typ, cnt, data_off + len(data)); data.extend(val)
    for t, ty, v in ifd0_items:
        entry(out0, t, ty, v)
    out0 += struct.pack("<HHII", 0x8769, 4, 1, exif_off)
    for t, ty, v in exif_items:
        entry(out1, t, ty, v)
    tiff = b"II*\0" + struct.pack("<I", ifd0_off) + struct.pack("<H", n0) + bytes(out0) + struct.pack("<I", 0) + struct.pack("<H", n1) + bytes(out1) + struct.pack("<I", 0) + bytes(data)
    seg = b"Exif\0\0" + tiff
    return jpg[:2] + b"\xff\xe1" + struct.pack(">H", len(seg) + 2) + seg + jpg[2:]


def jpeg(size=(400, 300)):
    return _exif(size, strip=True)


def with_sub(size, **over):
    return _exif(size, software=over.get("software"), dt_orig=over.get("dt", "2026:11:20 10:00:00"), px=over.get("px"))


def test_camera_original_is_verified():
    d = with_sub((400, 300))
    assert pv.check(d, 400, 300, CFG, NOW)["verified"]


def test_stripped_or_png_not_verified():
    r = pv.check(jpeg(), 400, 300, CFG, NOW)
    assert not r["verified"] and any("make" in x or "ينقص" in x for x in r["reasons"])
    assert not pv.check(b"\x89PNG....", 10, 10, CFG, NOW)["verified"]


def test_edited_software_rejected():
    assert not pv.check(with_sub((400, 300), software="Adobe Photoshop 24"), 400, 300, CFG, NOW)["verified"]


def test_cropped_dims_rejected_and_old_rejected():
    assert not pv.check(with_sub((400, 300), px=(4000, 3000)), 400, 300, CFG, NOW)["verified"]
    assert not pv.check(with_sub((400, 300), dt="2020:01:01 10:00:00"), 400, 300, CFG, NOW)["verified"]


def test_eligibility_uses_provenance_not_source():
    base = {"accepted": True, "deleted": False, "tier": "A", "source": "gallery", "metrics": {}}
    assert not is_eligible(base)
    ok = {**base, "metrics": {"capture": {"provenance": {"verified": True}}}}
    assert is_eligible(ok)


def test_evaluate_uses_original_dims_and_forwarded_exif():
    """الواجهة تقصّ الصورة فيضيع EXIF: التقييم من الحقول الممرَّرة وبُعدَي الأصل (لا بُعدَي القصّة)."""
    ex = {"make": "samsung", "model": "SM-G975U", "datetime_original": "2026:11:20 10:00:00", "exposure_time": 0.01, "px_x": 4032, "px_y": 3024}
    assert pv.evaluate(ex, 4032, 3024, CFG, NOW)["verified"]
    assert not pv.evaluate(ex, 1868, 2849, CFG, NOW)["verified"]          # أصل مقصوص مسبقاً من المستخدم
    assert not pv.evaluate({**ex, "software": "Adobe Photoshop"}, 4032, 3024, CFG, NOW)["verified"]


def test_missing_original_dims_is_not_verified():
    """قصّة معدَّلة بلا PixelXDimension/PixelYDimension لا تُقبل (تجربة صاحب المشروع: صورة قُصّت من المعرض فاجتازت دون هذا الشرط)."""
    ex = {"make": "samsung", "model": "SM-G975U", "datetime_original": "2026:11:20 10:00:00", "exposure_time": 0.01}
    r = pv.evaluate(ex, 2263, 3009, CFG, NOW)
    assert not r["verified"] and any("px_x" in x for x in r["reasons"])
