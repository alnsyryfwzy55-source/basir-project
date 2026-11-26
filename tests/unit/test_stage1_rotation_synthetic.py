import numpy as np
import pytest

from bench.rotation_calibration import pd_to_deg, run
from synthetic.eye_model import EyeModel, axis, geometry, render


def test_model_hirschberg_ratio_matches_published_range():
    # ADR-14: قياس حيوي 19.9 ± 1.9 درجة منشور/ملم (CI 16.1 إلى 23.6). النموذج يجب أن يقع داخل المدى المنشور
    m = EyeModel()
    ang = pd_to_deg(20)
    L, P, _, _ = geometry(m, ang, 0)
    mm = abs(P[0] - L[0]) / m.px_per_mm
    pd_per_mm = 20 / mm
    assert 16.1 <= pd_per_mm <= 23.6, pd_per_mm


def test_straight_gaze_glint_is_at_limbus_centre_and_axis_is_unit():
    L, P, _, _ = geometry(EyeModel(), 0.0, 0.0)
    assert np.hypot(*(np.array(P) - np.array(L))) < 1e-6
    assert np.linalg.norm(axis(13, -7)) == pytest.approx(1.0)


def test_vector_is_odd_and_monotonic_in_rotation():
    m = EyeModel()
    vs = []
    for pd in (-30, -10, 0, 10, 30):
        L, P, _, _ = geometry(m, pd_to_deg(abs(pd)) * np.sign(pd), 0.0)
        vs.append(P[0] - L[0])
    assert vs[0] > vs[1] > vs[2] > vs[3] > vs[4]
    assert vs[0] == pytest.approx(-vs[4], rel=1e-6) and vs[1] == pytest.approx(-vs[3], rel=1e-6)


def test_render_places_glint_at_ground_truth():
    from core.geometry.eye_target import find_glint
    m = EyeModel()
    img, (L, P) = render(m, 8.0, -3.0, noise_sigma=2.0, rng=np.random.default_rng(1))
    g = find_glint(img, (L[0], L[1]), 90)
    assert np.hypot(g[0] - P[0], g[1] - P[1]) < 0.1


@pytest.mark.parametrize("axis_name", ["yaw", "pitch"])
def test_rotation_pipeline_on_synthetic_linear_vs_cubic(axis_name):
    r = run(axis=axis_name)
    assert r["odd_cubic"]["rms_pd"] < 0.1                 # الاصطناعي: بعد حدّ ثلاثي فردي
    assert r["linear"]["rms_pd"] > 3 * r["odd_cubic"]["rms_pd"]   # الخطي وحده يترك انحياز منظور المركز
    assert 18.0 < abs(r["linear"]["pd_per_mm"]) < 22.0


def test_rotation_run_is_deterministic():
    assert run(pd_grid=[0, 10, 20, 30, 40]) == run(pd_grid=[0, 10, 20, 30, 40])
