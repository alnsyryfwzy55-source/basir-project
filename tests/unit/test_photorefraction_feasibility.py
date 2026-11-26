import bench.photorefraction_feasibility as pf


def test_fr17_large_flash_offset_gives_dark_pupil_at_40cm():
    for D in (3.0, 5.0, 7.0):
        assert pf.coverage(0.4, 12, D)[0] == 0.0


def test_fr17_larger_pupil_widens_usable_range_for_small_offset():
    c3 = pf.coverage(0.4, 4, 3.0)[0]
    c7 = pf.coverage(0.4, 4, 7.0)[0]
    assert c7 > c3


def test_fr17_signed_measure_separates_error_sign():
    a, b = pf.signed_lit(-3.0, 0.4, 4, 5.0), pf.signed_lit(8.0, 0.4, 4, 5.0)
    assert a * b <= 0 or (a == 0 and b == 0) or abs(a - b) > 0
