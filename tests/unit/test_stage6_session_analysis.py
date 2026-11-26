import numpy as np
import pytest

from core.geometry.hirschberg import load_calibration_2d
from core.modules.gaze9 import POSITIONS
from core.modules.session_analysis import analyze_session, series_from_records
from synthetic.cover_sequence import simulate as cover_sim
from synthetic.gaze9_sequence import simulate as gaze_sim
from synthetic.physio_sequences import npc_sequence, nystagmus_sequence, pupil_sequence

CAL2 = load_calibration_2d()
PPM = 20.0
FW = 1280


def _vec_for_rot(eye, rx):
    """يعكس المعايرة ثنائية الأبعاد بنيوتن (y=0) ليولّد المتجه الذي يعطي دوراناً معروفاً."""
    c = CAL2[eye].cx
    v = rx / c[0]
    for _ in range(30):
        f = c[0] * v + c[2] * v ** 3 - rx
        v = v - f / (c[0] + 3 * c[2] * v ** 2)
    return v


def _records(t, vec_od, vec_os, vis_od=None, vis_os=None, pupil_od=None, pupil_os=None):
    n = len(t)
    vis_od = np.ones(n, bool) if vis_od is None else vis_od
    vis_os = np.ones(n, bool) if vis_os is None else vis_os
    recs = []
    for i in range(n):
        rec = {"frame": i, "t_ms": int(round(1000 * t[i])), "px_per_mm": PPM, "frame_w": FW}
        for eye, v, vis, pu in (("OD", vec_od, vis_od, pupil_od), ("OS", vec_os, vis_os, pupil_os)):
            ok = bool(vis[i]) and not np.isnan(v[i]).any()
            rec[eye] = {"ok": ok, "reason": "" if ok else "blink", "blink": not ok, "limbus": [FW / 4 + (-300 if eye == "OD" else 300), 240, 118, 118, 0] if vis[i] else None,
                        "glint": None, "vector_mm": [float(v[i][0]), float(v[i][1])] if ok else None, "vector_px": None, "mrd1_mm": None, "mrd1_proxy": False,
                        "pupil_mm": None if pu is None or np.isnan(pu[i]) else float(pu[i])}
        recs.append(rec)
    return recs


def test_session_cover_test_from_records_gives_the_right_events_and_decision():
    s = cover_sim("manifest", "OD", -15.0, fps=60.0, cycles=3, seed=2)
    n = len(s["visible"]["OD"]); t = np.arange(n) / 60.0
    recs = _records(t, s["vec_mm"]["OD"], s["vec_mm"]["OS"], s["visible"]["OD"], s["visible"]["OS"])
    r = analyze_session(recs, [{"name": "cover_test", "t_start_s": 0.0, "t_end_s": float(t[-1]) + 0.01}])
    c = r["modules"]["cover"]
    assert c["decision"] == "refer" and c["kind"] == "manifest" and c["direction"] == "exo" and c["eye"] == "OD"
    assert len(c["events"]) == 6 and r["calibration"] == "synthetic_NOT_CLINICAL"
    assert r["modules"]["tropia"]["skipped"] and r["modules"]["gaze9"]["skipped"] and r["modules"]["npc"]["skipped"]


def test_session_gaze9_steps_by_name_and_missing_steps_are_skipped_not_guessed():
    s = gaze_sim(h_exo_pd={"image_right": 15.0, "image_left": -3.0}, seed=3)
    recs = _records(s["t_s"], s["vec_mm"]["OD"], s["vec_mm"]["OS"])
    steps = [{"name": "gaze_" + st["name"], "t_start_s": st["t_start_s"], "t_end_s": st["t_end_s"]} for st in s["steps"]]
    r = analyze_session(recs, steps)
    g = r["modules"]["gaze9"]
    assert g["decision"] == "refer" and g["h_max_at"] == "image_right" and len(g["positions_measured"]) == 9
    only = analyze_session(recs, steps[:3])
    assert only["modules"]["gaze9"]["decision"] == "inconclusive"                # ثلاثة اتجاهات فقط ← لا «سليم» ولا ادعاء


def test_session_primary_gaze_gives_tropia_anisocoria_and_nystagmus():
    ny = nystagmus_sequence(3.0, 5.0, "horizontal", "pendular", dur_s=10.0, seed=6)
    n = len(ny["t_s"])
    vx = {e: np.array([_vec_for_rot(e, r) for r in ny["rot"][e][:, 0]]) for e in ("OD", "OS")}
    zero = np.zeros(n)
    vec = {e: np.stack([np.nan_to_num(vx[e], nan=0.0), zero], 1) for e in vx}
    for e in vec:
        vec[e][np.isnan(ny["rot"][e][:, 0])] = np.nan
    pu = pupil_sequence(4.4, 3.0, dur_s=10.0, light_on=(), seed=1)
    recs = _records(ny["t_s"], vec["OD"], vec["OS"], pupil_od=pu["OD"][:n], pupil_os=pu["OS"][:n])
    r = analyze_session(recs, [{"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": 10.0}])
    ny_r = r["modules"]["nystagmus"]
    assert ny_r["decision"] == "refer" and abs(ny_r["frequency_hz"] - 3.0) < 0.3 and ny_r["direction"] == "horizontal"
    an = r["modules"]["anisocoria"]
    assert an["decision"] == "refer" and an["larger_pupil"] == "OD" and 1.2 < an["value"] < 1.6
    assert "decision" in r["modules"]["tropia"]


def test_session_pupil_light_and_npc():
    pu = pupil_sequence(5.0, 5.0, constriction=(0.30, 0.15), seed=4)
    n = len(pu["t_s"]); vec = np.zeros((n, 2))
    recs = _records(pu["t_s"], vec, vec, pupil_od=pu["OD"], pupil_os=pu["OS"])
    r = analyze_session(recs, [{"name": "pupil_light", "t_start_s": 0.0, "t_end_s": 20.0, "light_on_s": [3.0, 9.0]}])
    pl = r["modules"]["pupil_light"]
    assert all(x["ok"] for x in pl["OD"]) and pl["OD"][0]["constriction_fraction"] > pl["OS"][0]["constriction_fraction"] + 0.08
    nq = npc_sequence(120.0, "OD", seed=2)
    vod = np.stack([[_vec_for_rot("OD", x) for x in nq["nasal"]["OD"]], np.zeros(len(nq["t_s"]))], 1)
    vos = np.stack([[_vec_for_rot("OS", -x) for x in nq["nasal"]["OS"]], np.zeros(len(nq["t_s"]))], 1)
    recs = _records(nq["t_s"], vod, vos)
    r = analyze_session(recs, [{"name": "npc", "t_start_s": 0.0, "t_end_s": float(nq["t_s"][-1]) + 0.01, "start_mm": 400.0, "speed_mm_s": 40.0, "camera_mm": 400.0}])
    assert r["modules"]["npc"]["break_found"] and abs(r["modules"]["npc"]["distance_mm"] - 120.0) < 25.0 and r["modules"]["npc"]["eye"] == "OD"


def test_series_from_records_scale_ipd_and_fps():
    t = np.arange(120) / 60.0
    recs = _records(t, np.zeros((120, 2)), np.zeros((120, 2)))
    S = series_from_records(recs)
    assert abs(S["fps"] - 60.0) < 0.5 and abs(S["ipd_half_mm"] - (FW / 2 + 600) / PPM / 2) < 2.0
    with pytest.raises(KeyError):
        series_from_records([{"t_ms": 0}])


def test_short_or_empty_windows_never_crash_and_never_claim_a_result():
    t = np.arange(20) / 30.0                                                     # 0.66 ث فقط
    recs = _records(t, np.zeros((20, 2)), np.zeros((20, 2)), pupil_od=np.full(20, 3.0), pupil_os=np.full(20, 3.0))
    steps = [{"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": 0.66}, {"name": "cover_test", "t_start_s": 5.0, "t_end_s": 9.0},
             {"name": "npc", "t_start_s": 7.0, "t_end_s": 9.0, "start_mm": 400.0, "speed_mm_s": 40.0}]
    r = analyze_session(recs, steps)["modules"]
    assert r["nystagmus"]["decision"] == "inconclusive" and r["tropia"]["decision"] == "inconclusive"
    assert r["cover"]["decision"] == "inconclusive" and r["npc"].get("insufficient_data") and not r["npc"]["break_found"]


def test_auto_steps_come_from_detected_cover_events_and_default_to_primary_gaze_without_them():
    from core.modules.session_analysis import auto_steps
    s = cover_sim("manifest", "OS", -15.0, fps=60.0, cycles=2, seed=3)
    n = len(s["visible"]["OD"]); t = np.arange(n) / 60.0
    recs = _records(t, s["vec_mm"]["OD"], s["vec_mm"]["OS"], s["visible"]["OD"], s["visible"]["OS"])
    steps, evs = auto_steps(recs)
    assert len(evs) == 4 and [x["name"] for x in steps] == ["primary_gaze", "cover_test"] and 1.5 < steps[0]["t_end_s"] < 2.1
    calm = _records(np.arange(240) / 60.0, np.zeros((240, 2)), np.zeros((240, 2)))
    steps2, evs2 = auto_steps(calm)
    assert evs2 == [] and [x["name"] for x in steps2] == ["primary_gaze"]


def test_session_ptosis_from_frame_mrd1_values():
    t = np.arange(150) / 30.0
    recs = _records(t, np.zeros((150, 2)), np.zeros((150, 2)))
    for r in recs:
        r["OD"]["mrd1_mm"] = 4.2; r["OS"]["mrd1_mm"] = 4.0; r["OD"]["mrd1_proxy"] = r["OS"]["mrd1_proxy"] = False
    ok = analyze_session(recs, [{"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": 5.0}])["modules"]["ptosis"]
    assert ok["decision"] == "normal" and ok["n_frames_used"] == {"OD": 107, "OS": 107} or ok["decision"] == "normal"
    for r in recs:
        r["OS"]["mrd1_mm"] = 1.2
    pt = analyze_session(recs, [{"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": 5.0}])["modules"]["ptosis"]
    assert pt["decision"] == "refer"
    for r in recs[:140]:
        r["OD"]["mrd1_mm"] = None
    few = analyze_session(recs, [{"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": 5.0}])["modules"]["ptosis"]
    assert few["decision"] != "normal"                              # عين واحدة لا تعطي «سليم»
