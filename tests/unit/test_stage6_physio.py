import copy

import numpy as np
import pytest

from core.geometry.eye_target import MeasureError
from core.geometry.pupil import fit_pupil
from core.modules.eye_frame import measure_eye
from core.modules.npc import npc_break
from core.modules.nystagmus import analyze_nystagmus, load_cfg as nys_cfg
from core.modules.pupil import anisocoria, light_response, load_cfg as pup_cfg
from synthetic.eye_model import EyeModel, geometry, render, render_labels
from synthetic.physio_sequences import npc_sequence, nystagmus_sequence, pupil_sequence

FPS = 60.0


def _pupil_error_mm(r_mm, yaw, pitch, seed):
    m = EyeModel(pupil_r_mm=r_mm)
    img, _ = render(m, yaw, pitch, noise_sigma=2.0, blur_sigma=0.8, rng=np.random.default_rng(seed))
    e = measure_eye(img, render_labels(m, yaw, pitch), m.px_per_mm)
    pf = fit_pupil(img, e.limbus[:2], e.limbus[2:4], glint=e.glint)
    ring = geometry(m, yaw, pitch)[3]
    truth_px = 2.0 * float(np.mean(np.hypot(ring[:, 0] - ring[:, 0].mean(), ring[:, 1] - ring[:, 1].mean())))
    return abs(pf.diameter_px - truth_px) / m.px_per_mm


def test_fr16_pupil_diameter_matches_synthetic_truth_over_a_range_of_sizes_and_gaze():
    errs = [_pupil_error_mm(r, yaw, pitch, i) for i, (r, yaw, pitch) in enumerate(
        [(1.5, 0, 0), (2.0, 6, -3), (2.5, -8, 4), (3.0, 0, 0), (3.5, 5, 5)])]
    assert max(errs) < 0.12, errs                                    # ملم (بكسل واحد = 0.05 ملم عند 20 بكسل/ملم)


def test_fr16_pupil_refuses_without_contrast_and_accepts_bgr_input():
    m = EyeModel()
    img, _ = render(m, 0, 0, noise_sigma=1.0, rng=np.random.default_rng(0))
    e = measure_eye(img, render_labels(m, 0, 0), m.px_per_mm)
    with pytest.raises(MeasureError):
        fit_pupil(np.full_like(img, 90), e.limbus[:2], e.limbus[2:4], glint=e.glint)
    bgr = np.stack([img] * 3, -1)
    a = fit_pupil(img, e.limbus[:2], e.limbus[2:4], glint=e.glint)
    b = fit_pupil(bgr, e.limbus[:2], e.limbus[2:4], glint=e.glint)
    assert abs(a.diameter_px - b.diameter_px) < 1e-6
    with pytest.raises(ValueError):
        fit_pupil(np.zeros((3, 3, 3, 3)), (1, 1), (1, 1))


def test_fr16_anisocoria_decisions_and_validation():
    s = pupil_sequence(4.0, 4.0, seed=1, light_on=())
    assert anisocoria(s["OD"], s["OS"], 40.0)["decision"] == "normal"
    big = anisocoria(pupil_sequence(5.0, 3.2, seed=2, light_on=())["OD"], pupil_sequence(5.0, 3.2, seed=2, light_on=())["OS"], 40.0)
    assert big["decision"] == "refer" and big["larger_pupil"] == "OD" and "anisocoria_refer_mm" in big["reasons"][0]
    s2 = pupil_sequence(4.0, 3.05, seed=3, light_on=())
    assert anisocoria(s2["OD"], s2["OS"], 40.0)["decision"] == "inconclusive"      # قرب العتبة
    cfg = copy.deepcopy(pup_cfg()); cfg["anisocoria_refer_mm"] = 5.0
    sb = pupil_sequence(5.0, 3.2, seed=2, light_on=())
    assert anisocoria(sb["OD"], sb["OS"], 40.0, cfg)["decision"] == "normal"
    lit = pupil_sequence(4.0, 4.0, seed=5)                                     # بإضاءة متغيرة: الفرق المتماثل ضمن إطارات الضوء ثابت لكن الانقباض يُغيّر المطلق
    base = anisocoria(lit["OD"], lit["OS"], 40.0, mask=lit["t_s"] < 2.5)
    assert base["decision"] == "normal" and base["n_frames_used"] < len(lit["t_s"])
    with pytest.raises(ValueError):
        anisocoria(lit["OD"], lit["OS"], 40.0, mask=np.ones(5, bool))
    with pytest.raises(ValueError):
        anisocoria([1, 2], [1], 40.0)
    assert anisocoria([np.nan], [np.nan], 40.0)["decision"] == "inconclusive"


def test_fr16_light_response_recovers_constriction_and_latency():
    s = pupil_sequence(5.0, 5.0, constriction=(0.30, 0.15), seed=4)
    for eye, c in (("OD", 0.30), ("OS", 0.15)):
        r = light_response(s["t_s"], s[eye], s["light_on_s"][0], FPS)
        expected = c * (1 - np.exp(-(3.0 - 0.25) / 0.4))
        assert r["ok"] and abs(r["constriction_fraction"] - expected) < 0.04, (eye, r)
    assert 0.2 < r["latency_s"] < 1.5 or r["latency_s"] is None
    short = light_response(s["t_s"][:50], s["OD"][:50], 1.0, FPS)
    assert not short["ok"]


def test_fr16_nystagmus_frequency_amplitude_direction_and_waveform():
    for freq, amp, axis, wave in ((3.0, 4.0, "horizontal", "pendular"), (2.0, 5.0, "horizontal", "jerk"), (4.0, 4.0, "vertical", "pendular")):
        s = nystagmus_sequence(freq, amp, axis, wave, seed=int(freq))
        r = analyze_nystagmus(s["rot"]["OD"], s["rot"]["OS"], FPS)
        assert r["decision"] == "refer" and r["direction"] == axis and abs(r["frequency_hz"] - freq) < 0.25, r
        assert r["waveform"] == wave, (wave, r["axes"][axis])
        assert abs(r["axes"][axis]["amplitude_pd"] - amp) < 2.0


def test_fr16_no_nystagmus_slow_drift_small_amplitude_and_missing_data():
    s = nystagmus_sequence(0.0, 0.0, seed=1)
    assert analyze_nystagmus(s["rot"]["OD"], s["rot"]["OS"], FPS)["decision"] == "normal"       # انجراف بطيء وضجيج فقط
    s = nystagmus_sequence(3.0, 1.2, seed=2)                                                    # ≈ 0.7° أقل من 1°
    assert analyze_nystagmus(s["rot"]["OD"], s["rot"]["OS"], FPS)["decision"] != "refer"
    s = nystagmus_sequence(3.0, 5.0, seed=3, nan_fraction=0.5)
    assert analyze_nystagmus(s["rot"]["OD"], s["rot"]["OS"], FPS)["decision"] == "inconclusive"   # إطارات صالحة قليلة: لا «سليم» ولا ادعاء
    cfg = copy.deepcopy(nys_cfg()); cfg["min_amplitude_deg"] = 30.0
    s = nystagmus_sequence(3.0, 4.0, seed=4)
    assert analyze_nystagmus(s["rot"]["OD"], s["rot"]["OS"], FPS, cfg)["decision"] == "normal"
    with pytest.raises(ValueError):
        analyze_nystagmus(np.zeros((10, 2)), np.zeros((9, 2)), FPS)


def test_fr16_npc_break_distance_and_eye():
    for brk, eye in ((120.0, "OD"), (80.0, "OS")):
        s = npc_sequence(brk, eye, seed=1)
        r = npc_break(s["t_s"], s["nasal"]["OD"], s["nasal"]["OS"], s["start_mm"], s["speed_mm_s"], s["ipd_half_mm"], s["camera_mm"], FPS)
        assert r["break_found"] and r["eye"] == eye and abs(r["distance_mm"] - brk) < 15.0, r
    s = npc_sequence(None, seed=2)
    r = npc_break(s["t_s"], s["nasal"]["OD"], s["nasal"]["OS"], s["start_mm"], s["speed_mm_s"], s["ipd_half_mm"], s["camera_mm"], FPS)
    assert not r["break_found"] and "no clinical decision" in r["note"]
    with pytest.raises(ValueError):
        npc_break(s["t_s"], s["nasal"]["OD"], s["nasal"]["OS"], 100.0, 40.0, 31.0, 400.0, FPS)    # الهدف يعبر الصفر


def test_fr16_npc_reports_a_descriptive_reference_not_a_decision():
    s = npc_sequence(120.0, "OD", seed=1)
    r = npc_break(s["t_s"], s["nasal"]["OD"], s["nasal"]["OS"], s["start_mm"], s["speed_mm_s"], s["ipd_half_mm"], s["camera_mm"], FPS)
    assert "advisory" in r and "beyond" in r["advisory"] and "decision" not in r
    near = npc_sequence(50.0, "OS", speed_mm_s=20.0, seed=2)       # بطيء كي يبقى وقت كافٍ بعد الانكسار قبل نهاية التسجيل عند 40 ملم
    r2 = npc_break(near["t_s"], near["nasal"]["OD"], near["nasal"]["OS"], near["start_mm"], near["speed_mm_s"], near["ipd_half_mm"], near["camera_mm"], FPS)
    assert r2["break_found"] and "within" in r2["advisory"]
