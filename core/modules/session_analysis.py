"""من سجل الإطارات وخطوات الجلسة إلى نتائج كل وحدة (حول ظاهر، تغطية، اتجاهات تسعة، حدقة، رأرأة، تقارب) — ربط المراحل 3 إلى 6 بفيديو واحد.

الخطوات (من session.json أو ملف يدوي): قائمة {name, t_start_s, t_end_s, ...}: `primary_gaze` (الأمامي: حول ظاهر، تفاوت الحدقتين، رأرأة)، `cover_test`،
`gaze_<اتجاه>` (التسعة بأسماء core.modules.gaze9.POSITIONS)، `pupil_light` مع `light_on_s: [...]` مطلقة، و`npc` مع `start_mm` و`speed_mm_s` و`camera_mm`.
خطوة غائبة ← «skipped» بسبب مكتوب. لا نتيجة تُخمَّن من إطارات غير كافية: كل وحدة تعيد «غير حاسم» بسببها. المعايرة المستعملة **اصطناعية** حتى تُعايَر على النموذج الميكانيكي.
"""
from __future__ import annotations

import numpy as np

from core.decision.session_decision import decide_session
from core.decision.cover_rules import decide_cover
from core.decision.gaze9_rules import decide_gaze9
from core.decision.tropia_rules import decide_tropia
from core.geometry.hirschberg import load_calibration, load_calibration_2d
from core.aggregation.robust import InsufficientFrames, robust_mean_ci
from core.modules.cover import aggregate_events, analyze_event, detect_cover_events
from core.modules.gaze9 import POSITIONS, deviation_by_position, window_vectors
from core.modules.gaze9 import load_cfg as gaze_pipeline_cfg
from core.decision.gaze9_rules import load_cfg as gaze_decision_cfg
from core.decision.ptosis_rules import decide_ptosis
from core.modules.ptosis import LidMeasurement
from core.modules.npc import npc_break
from core.modules.nystagmus import analyze_nystagmus
from core.modules.pupil import anisocoria, light_response
from core.modules.tropia import measure_deviation
from core.decision.tropia_rules import load_cfg as tropia_cfg
from core.decision.cover_rules import load_cfg as cover_cfg
from core.modules.cover import load_detect_cfg as cover_detect_cfg

SETTLE_S = 0.7
MIN_FRAMES = 20


def series_from_records(records: list[dict]) -> dict:
    t = np.array([r["t_ms"] for r in records], float) / 1000.0
    out = {"t_s": t, "px_per_mm": float(np.median([r["px_per_mm"] for r in records])), "vec": {}, "visible": {}, "pupil": {}}
    for eye in ("OD", "OS"):
        v = np.full((len(records), 2), np.nan)
        vis = np.zeros(len(records), bool)
        pup = np.full(len(records), np.nan)
        for i, r in enumerate(records):
            e = r[eye]
            vis[i] = e["limbus"] is not None or e["ok"]
            if e["ok"] and e["vector_mm"] is not None:
                v[i] = e["vector_mm"]
            if e.get("pupil_mm") is not None:
                pup[i] = e["pupil_mm"]
        out["vec"][eye], out["visible"][eye], out["pupil"][eye] = v, vis, pup
    out["fps"] = (len(t) - 1) / float(t[-1] - t[0]) if len(t) > 1 and t[-1] > t[0] else 0.0       # متوسط (t_ms مقرّب لميلي ثانية فالوسيط يشوّه 60 إلى 58.8)
    ipd = []
    for r in records:
        if r["OD"]["limbus"] and r["OS"]["limbus"] and r.get("frame_w"):
            ipd.append(((r["frame_w"] // 2 + r["OS"]["limbus"][0]) - r["OD"]["limbus"][0]) / r["px_per_mm"])
    out["ipd_half_mm"] = float(np.median(ipd)) / 2 if ipd else 31.0
    return out


def _rot(vec: np.ndarray, cal) -> np.ndarray:
    out = np.full_like(vec, np.nan)
    for i, (x, y) in enumerate(vec):
        if not (np.isnan(x) or np.isnan(y)):
            out[i] = cal.rot(x, y)
    return out


def _step(steps, name):
    return next((s for s in steps if s["name"] == name), None)


def _window(t, st, settle=SETTLE_S):
    return (t >= st["t_start_s"] + settle) & (t < st["t_end_s"])


def analyze_session(records: list[dict], steps: list[dict]) -> dict:
    S = series_from_records(records)
    t, fps, ppm = S["t_s"], S["fps"], S["px_per_mm"]
    cal1, cal2 = load_calibration(), load_calibration_2d()
    rot = {e: _rot(S["vec"][e], cal2[e]) for e in ("OD", "OS")}
    res = {"fps_effective": round(fps, 2), "px_per_mm": round(ppm, 2), "ipd_half_mm_estimated": round(S["ipd_half_mm"], 2),
           "calibration": "synthetic_NOT_CLINICAL", "modules": {}}
    M = res["modules"]
    # الأمامي: حول ظاهر، تفاوت الحدقتين، رأرأة
    st = _step(steps, "primary_gaze")
    if st is None:
        for k in ("tropia", "anisocoria", "nystagmus"):
            M[k] = {"skipped": "no primary_gaze step"}
    else:
        w = _window(t, st)
        vm = {e: S["vec"][e][w] for e in ("OD", "OS")}
        med = {e: (np.nanmedian(vm[e], 0) if (~np.isnan(vm[e]).any(1)).sum() >= MIN_FRAMES else None) for e in vm}
        tcfg = tropia_cfg()
        sy = max([tcfg["vector_sigma_px"]] + [float(np.median([r[e]["limbus_spread_px"][1] for r, ww in zip(records, w) if ww and r[e].get("limbus_spread_px")] or [0.0])) for e in ("OD", "OS")])
        M["tropia"] = decide_tropia(None if med["OD"] is None or med["OS"] is None else
                                    measure_deviation(med["OD"], med["OS"], cal1["OD"], cal1["OS"], ppm, tcfg["vector_sigma_px"], sy), tcfg)
        M["anisocoria"] = anisocoria(S["pupil"]["OD"], S["pupil"]["OS"], ppm, mask=w)
        M["nystagmus"] = analyze_nystagmus(rot["OD"][w], rot["OS"][w], fps)
    # التدلي (MRD1) من إطارات النظر الأمامي (أو الفيديو كله إن لم توجد خطوة): وسيط MRD1 لكل عين، والبديل (proxy) إن غلبت إطاراته
    st_p = _step(steps, "primary_gaze")
    wmask = _window(t, st_p) if st_p else np.ones(len(t), bool)
    lm = {}
    idx = np.flatnonzero(wmask)
    for eye in ("OD", "OS"):
        bad = np.array([not records[i][eye]["ok"] for i in range(len(records))])
        near_bad = np.zeros(len(records), bool)                              # الإطارات المجاورة لرمش أو اختفاء (±3): الجفن في انتقال فلا تمثّل الراحة
        for i in np.flatnonzero(bad):
            near_bad[max(i - 3, 0):i + 4] = True
        sel = [i for i in idx if records[i][eye].get("mrd1_mm") is not None and not near_bad[i]]
        if len(sel) >= MIN_FRAMES:
            vals = np.array([records[i][eye]["mrd1_mm"] for i in sel])
            try:
                rm = robust_mean_ci(vals)
                med_mm, ci = rm.mean, [rm.ci95[0], rm.ci95[1]]
            except InsufficientFrames:
                med_mm, ci = float(np.median(vals)), None
            proxy = float(np.mean([records[i][eye].get("mrd1_proxy", False) for i in sel])) > 0.5
            lm[eye] = LidMeasurement(True, "", mrd1_px=med_mm * ppm, mrd1_mm=med_mm, proxy=proxy, quality={"n_frames": len(sel), "ci95": ci})
        else:
            lm[eye] = None
    M["ptosis"] = decide_ptosis(lm["OD"], lm["OS"], ppm)
    M["ptosis"]["n_frames_used"] = {e: (lm[e].quality["n_frames"] if lm[e] else 0) for e in lm}
    M["ptosis"]["mrd1_temporal_ci95_mm"] = {e: (lm[e].quality.get("ci95") if lm[e] else None) for e in lm}
    # التغطية
    st = _step(steps, "cover_test")
    if st is None:
        M["cover"] = {"skipped": "no cover_test step"}
    else:
        sel = (t >= st["t_start_s"]) & (t < st["t_end_s"])
        idx0 = int(np.argmax(sel)) if sel.any() else 0
        vis_od, vis_os = S["visible"]["OD"][sel], S["visible"]["OS"][sel]
        dc = cover_detect_cfg()
        evs = detect_cover_events(vis_od, vis_os, fps, dc["min_cover_s"], dc["max_gap_s"], dc["max_blink_s"])
        rl = {e: rot[e][sel] for e in ("OD", "OS")}
        agg = aggregate_events([analyze_event(ev, rl, fps) for ev in evs], cover_cfg()["max_spread_pd"])
        M["cover"] = decide_cover(agg, {e: sum(x.eye == e for x in evs) for e in ("OD", "OS")})
        M["cover"]["events"] = [{"eye": e.eye, "t_on_s": round(float(t[idx0]) + e.t_on_s, 2), "t_off_s": round(float(t[idx0]) + e.t_off_s, 2), "uncertain": e.uncertain} for e in evs]
    # اتجاهات النظر التسعة
    gsteps = [{"name": s["name"][5:], "t_start_s": s["t_start_s"], "t_end_s": s["t_end_s"]} for s in steps
              if s["name"].startswith("gaze_") and s["name"][5:] in {p[0] for p in POSITIONS}]
    if not gsteps:
        M["gaze9"] = {"skipped": "no gaze_<position> steps"}
    else:
        pc, dc = gaze_pipeline_cfg(), gaze_decision_cfg()
        wv = window_vectors(t, S["vec"]["OD"], S["vec"]["OS"], gsteps, fps, pc)
        M["gaze9"] = decide_gaze9(deviation_by_position(wv, cal2, ppm, dc["vector_sigma_px"], eye_x_mm=S["ipd_half_mm"], cfg=pc), dc)
    # الاستجابة للضوء
    st = _step(steps, "pupil_light")
    if st is None or not st.get("light_on_s"):
        M["pupil_light"] = {"skipped": "no pupil_light step with light_on_s"}
    else:
        M["pupil_light"] = {e: [light_response(t, S["pupil"][e], on, fps) for on in st["light_on_s"]] for e in ("OD", "OS")}
    # نقطة التقارب
    st = _step(steps, "npc")
    if st is None:
        M["npc"] = {"skipped": "no npc step"}
    else:
        sel = (t >= st["t_start_s"]) & (t < st["t_end_s"])
        tt = t[sel] - st["t_start_s"]
        if sel.sum() < 10:
            M["npc"] = {"module": "npc", "break_found": False, "insufficient_data": True, "note": "fewer than 10 frames in the npc step: no result"}
        else:
            M["npc"] = npc_break(tt, rot["OD"][sel][:, 0], -rot["OS"][sel][:, 0], st["start_mm"], st["speed_mm_s"], S["ipd_half_mm"], st.get("camera_mm", 400.0), fps)
    res["session_decision"] = decide_session(M)
    return res


def auto_steps(records: list[dict]) -> tuple[list[dict], list]:
    """خطوات افتراضية من أحداث الغطاء المكتشفة: النظر الأمامي من البداية حتى قبل أول غطاء، وفحص التغطية على الفيديو كله. بلا أحداث ← الكل «نظرة أمامية»."""
    S = series_from_records(records)
    t, fps = S["t_s"], S["fps"]
    dc = cover_detect_cfg()
    evs = detect_cover_events(S["visible"]["OD"], S["visible"]["OS"], fps, dc["min_cover_s"], dc["max_gap_s"], dc["max_blink_s"]) if fps > 0 else []
    t_end = float(t[-1]) + 1.0 / max(fps, 1.0)
    if not evs:
        return [{"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": t_end}], []
    first = float(t[evs[0].frame_on])
    steps = [{"name": "cover_test", "t_start_s": 0.0, "t_end_s": t_end}]
    if first > 1.5:
        steps.insert(0, {"name": "primary_gaze", "t_start_s": 0.0, "t_end_s": max(first - 0.2, 0.5)})
    return steps, evs
