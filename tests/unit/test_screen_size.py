"""ADR-36: حجم الشاشة دون بطاقة (EDID أو القطر بالبوصة) ومدى حدة البصر عند 1.5 م."""
import math

import pytest

from core.calibration import screen_size as ss
from core.visual_acuity.geometry import measurable_range


def edid(w_px=1920, h_px=1080, w_mm=344, h_mm=194, w_cm=34, h_cm=19, dtd=True):
    b = bytearray(128)
    b[:8] = b"\x00\xff\xff\xff\xff\xff\xff\x00"
    b[21], b[22] = w_cm, h_cm
    if dtd:
        b[54], b[55] = 0x3A, 0x3E                                                # ساعة بكسل غير صفرية
        b[56], b[58] = w_px & 0xFF, (w_px >> 8) << 4
        b[59], b[61] = h_px & 0xFF, (h_px >> 8) << 4
        b[66], b[67], b[68] = w_mm & 0xFF, h_mm & 0xFF, ((w_mm >> 8) << 4) | (h_mm >> 8)
    b[127] = (-sum(b[:127])) % 256
    return bytes(b)


def test_parse_edid_reads_native_resolution_and_mm():
    e = ss.parse_edid(edid())
    assert e["native_px"] == (1920, 1080) and e["width_mm"] == 344 and e["height_mm"] == 194 and e["source"] == "edid_mm"


def test_parse_edid_rejects_bad_header_checksum_and_short():
    good = bytearray(edid())
    assert ss.parse_edid(b"x" * 128) is None and ss.parse_edid(bytes(good[:100])) is None
    good[30] ^= 0xFF
    assert ss.parse_edid(bytes(good)) is None


def test_parse_edid_falls_back_to_cm_when_mm_is_implausible():
    e = ss.parse_edid(edid(w_mm=0, h_mm=0))
    assert e["source"] == "edid_cm" and e["width_mm"] == 340


def test_pick_matches_resolution_and_computes_scale_and_diagonal():
    e = ss.pick([ss.parse_edid(edid())], 1920, 1080)
    assert e["px_per_mm"] == pytest.approx(1920 / 344) and e["diag_in"] == pytest.approx(15.6, abs=0.1)
    assert ss.pick([ss.parse_edid(edid())], 1366, 768) is None                    # دقة غير أصلية ← لا تخمين


def test_pick_refuses_ambiguous_monitors_with_same_resolution_but_different_size():
    a, b = ss.parse_edid(edid()), ss.parse_edid(edid(w_mm=527, h_mm=296, w_cm=53, h_cm=30))
    assert ss.pick([a, b], 1920, 1080) is None
    assert ss.pick([a, a], 1920, 1080) is not None


def test_diagonal_gives_scale_and_validates_input():
    assert ss.px_per_mm_from_diagonal(15.6, 1920, 1080) == pytest.approx(math.hypot(1920, 1080) / (15.6 * 25.4))
    for bad in (0, 3, 120):
        with pytest.raises(ValueError):
            ss.px_per_mm_from_diagonal(bad, 1920, 1080)


def test_read_edids_never_raises_without_displays():
    assert isinstance(ss.read_edids(), list)


def test_default_station_distance_1_5m_measures_down_to_near_6_over_7_5_on_a_typical_laptop():
    lo, hi = measurable_range(1500, ss.px_per_mm_from_diagonal(15.6, 1920, 1080), (1920, 1080))
    assert lo < 0.12 and hi - lo > 1.0                                            # مدى واسع كافٍ للجلسة (الشرط في Session: ≥ 0.8)
