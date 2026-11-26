"""تشغيل سلسلة المرحلة 1 على صورة ثابتة لعينين (نموذج أولي بحثي، ليس تشخيصاً).

    python -m bench.run_photo photo.jpg --weights model_best.pt [--px-per-mm 39] [--out outdir]

الصورة تُقسم عند المنتصف إلى نصفين (كما دُرّب النموذج: كل نصف عين)، ثم `measure_eye` على كل نصف. كل القياس على الصورة الأصلية.
بلا ملصق معايرة تكون الملّيمترات تقريبية (--px-per-mm مفترض) ولا تُحوَّل إلى درجات منشور: هذا من المرحلة 3 وغير مُعتمد.
المخرجات: result_photo.json وoverlay.jpg. أي فشل يُكتب سبباً، ولا قرار «سليم/حول» يصدر.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path

import cv2
import numpy as np

from core.geometry.limbus_mask import fit_limbus_from_labels
import hashlib

from core.decision import gaze_deviation
from core.decision.ptosis_rules import decide_ptosis
from core.decision.tropia_rules import decide_tropia, load_cfg as load_tropia_cfg
from core.geometry.hirschberg import load_calibration
from core.modules.tropia import measure_deviation
from core.geometry.eye_target import MeasureError
from core.geometry.pupil import fit_pupil
from core.modules.pupil import anisocoria
from core.report.ptosis_report import write_report
from core.modules.ptosis import LidMeasurement, measure_lids, measure_lids_from_limbus, measure_lids_relaxed
from core.modules.eye_frame import POPULATION_LIMBUS_RADIUS_MM, measure_eye
from core.perception.onnx_segmenter import load_segmenter
from core.modules.anterior import lid_coverage, redness_index
from core.decision.anterior_rules import decide_lid_height, decide_redness
from core.decision.ptosis_rules import decide_one_eye_closed


def run(photo: Path, weights: Path, px_per_mm: float | None, out: Path, seg=None) -> dict:
    """px_per_mm=None: يُقدَّر لكل عين من الحوف الحر (قطر القزحية السكاني 11.8 ملم ±4%): تقريبي، لا يُستعمل لدرجات المنشور."""
    img = cv2.imread(str(photo))
    if img is None:
        raise SystemExit(f"cannot read image: {photo}")
    H, W = img.shape[:2]
    seg = seg or load_segmenter(weights)
    vis, res, labs = img.copy(), {}, {}
    for name, x0, x1 in (("image_left_eye", 0, W // 2), ("image_right_eye", W // 2, W)):
        patch = img[:, x0:x1]
        lab = seg.labels(patch)
        labs[name] = (lab, x0)
        ppm = px_per_mm
        if ppm is None:
            try:
                ppm = float(np.mean(fit_limbus_from_labels(lab).axes)) / POPULATION_LIMBUS_RADIUS_MM
            except Exception as e:                       # لا تقدير ← رفض بسبب مكتوب
                res[name] = {"ok": False, "reason": f"scale_estimate: {e}"}
                continue
        r = measure_eye(cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY), lab, ppm)
        res[name] = {**asdict(r), "px_per_mm_used": ppm}
        if r.limbus is not None:                                                   # الحدقة من القناة الحمراء للصورة الأصلية (تجريبي)
            try:
                pf = fit_pupil(patch, r.limbus[:2], r.limbus[2:4], glint=r.glint)
                res[name]["pupil"] = {"diameter_px": pf.diameter_px, "diameter_mm_apparent": pf.diameter_px / ppm, "median_edge_contrast": pf.median_contrast}
            except MeasureError as err:
                res[name]["pupil"] = {"refused": str(err)}
        lm = None
        if r.ok:
            lm = measure_lids(lab, r.glint, ppm)
        elif r.limbus is not None and r.reason.startswith("glint"):
            lm = measure_lids_from_limbus(lab, r.limbus, ppm)                      # اللمعة غائبة: تقدير من مركز الحوف
        if lm is not None:
            res[name]["lids"] = asdict(lm)
            if lm.ok and r.ok:
                gx = int(r.glint[0]) + x0
                cv2.line(vis, (gx, int(lm.upper_margin_y)), (gx, int(lm.lower_margin_y)), (0, 255, 255), 5)
        if r.ok:
            cx, cy, a, b, th = r.limbus
            cv2.ellipse(vis, ((cx + x0, cy), (2 * a, 2 * b), th), (0, 255, 0), 3)
            cv2.circle(vis, (int(r.glint[0] + x0), int(r.glint[1])), 8, (0, 0, 255), -1)
    for name, (lab, x0) in labs.items():                                          # الجزء الأمامي: احمرار الصلبة وتغطية الجفن للقزحية (ADR-38)
        e = res.get(name, {})
        lim = e.get("limbus")
        patch = img[:, x0: x0 + lab.shape[1]]
        e["redness"] = redness_index(patch, lab, lim) if lim else {"ok": False, "reason": "no limbus"}
        lids_ = e.get("lids") or {}
        e["lid_cover"] = lid_coverage(lim, lids_.get("upper_margin_y") if lids_.get("ok") else None, e.get("px_per_mm_used") or 0) if lim else {"ok": False, "reason": "no limbus"}
    ppm_ok = [res[n]["px_per_mm_used"] for n in res if res[n].get("ok") and "px_per_mm_used" in res[n]]
    if ppm_ok:                                                                    # عين فشلت مطابقتها المعتادة: مسار التدلي الشديد بمقياس العين الأخرى
        for name, (lab, x0) in labs.items():
            if "lids" in res[name] or res[name].get("ok"):
                continue
            lm_r = measure_lids_relaxed(lab, float(np.mean(ppm_ok)))
            res[name]["lids"] = asdict(lm_r)
            res[name]["lids_path"] = "relaxed_limbus_proxy"
    ppms = [res[n]["px_per_mm_used"] for n in res if "px_per_mm_used" in res[n]]
    pd = [res.get(n, {}).get("pupil", {}).get("diameter_px") for n in ("image_left_eye", "image_right_eye")]
    aniso = None
    if all(x is not None for x in pd) and ppms:
        aniso = anisocoria([pd[0] / float(np.mean(ppms))], [pd[1] / float(np.mean(ppms))], float(np.mean(ppms)))
        aniso["EXPERIMENTAL"] = "single frame; apparent diameter through the cornea; scale from iris (approximate); not a diagnosis"
    lm = {}
    for key, name in (("OD", "image_left_eye"), ("OS", "image_right_eye")):          # يسار الصورة = العين اليمنى للمريض
        d = res.get(name, {}).get("lids")
        lm[key] = LidMeasurement(**d) if d else None
    decision = decide_ptosis(lm["OD"], lm["OS"], float(np.mean(ppms))) if ppms else None
    qs = {k: (res.get(n, {}).get("quality") or {}) for k, n in (("OD", "image_left_eye"), ("OS", "image_right_eye"))}
    one_closed = decide_one_eye_closed(qs["OD"].get("iris_visible_fraction"), qs["OS"].get("iris_visible_fraction"), bool(qs["OD"].get("blink")), bool(qs["OS"].get("blink")))
    tropia = None                                    # تجريبي: معايرة اصطناعية فقط ولا ضمان أن الشخص ثبّت على العدسة (انظر reports)
    if ppms and all(res.get(n, {}).get("ok") for n in ("image_left_eye", "image_right_eye")):
        cal, tcfg = load_calibration(), load_tropia_cfg()
        dev = measure_deviation(res["image_left_eye"]["vector_mm"], res["image_right_eye"]["vector_mm"], cal["OD"], cal["OS"], float(np.mean(ppms)), tcfg["vector_sigma_px"],
                                  max([tcfg["vector_sigma_px"]] + [(res[n].get("limbus_spread_px") or [0, 0])[1] for n in ("image_left_eye", "image_right_eye")]))
        tropia = {**decide_tropia(dev, tcfg), "EXPERIMENTAL": "synthetic calibration only; fixation on the lens not verified; not a diagnosis"}
    ok_names = [n for n in ("image_left_eye", "image_right_eye") if res.get(n, {}).get("limbus")]      # عين لها حوف مطابَق (ولو غابت لمعتها)
    if tropia is None and len(ok_names) == 1:                                    # عين واحدة قيست والأخرى قزحيتها عند الزاوية: ميل شديد يُحال (ADR-52)
        other = "image_right_eye" if ok_names[0] == "image_left_eye" else "image_left_eye"
        lim_ok = res[ok_names[0]].get("limbus")
        if lim_ok:
            ref = float(np.pi * lim_ok[2] * lim_ok[3])
            st = gaze_deviation.iris_edge_stats(labs[other][0])
            if gaze_deviation.at_canthus(st, ref):
                tropia = gaze_deviation.decide("OD" if other == "image_left_eye" else "OS", st)
    out.mkdir(parents=True, exist_ok=True)
    doc = {"photo": photo.name, "size": [W, H], "px_per_mm_assumed": px_per_mm if px_per_mm else "auto (from iris, approximate)",
           "note": "research prototype; uncalibrated; not a diagnosis; no prism-diopter conversion (Stage 3 not authorized)",
           "eyes": res, "redness_decision": decide_redness(res.get("image_left_eye", {}).get("redness"), res.get("image_right_eye", {}).get("redness")),
           "lidheight_decision": decide_lid_height(res.get("image_left_eye", {}).get("lid_cover"), res.get("image_right_eye", {}).get("lid_cover")),
           "ptosis_decision": decision, "one_eye_closed_decision": one_closed, "tropia_experimental": tropia, "anisocoria_experimental": aniso}
    (out / "result_photo.json").write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    cv2.imwrite(str(out / "overlay.jpg"), cv2.resize(vis, None, fx=0.4, fy=0.4))
    if decision is not None:
        write_report(decision, out, out / "overlay.jpg", hashlib.sha256(Path(weights).read_bytes()).hexdigest())
    return doc


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("photo", type=Path)
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--px-per-mm", type=float, default=None, help="بلا قيمة: تقدير تقريبي من القزحية")
    ap.add_argument("--sticker-mm", type=float, default=None, help="قطر ملصق المعايرة الدائري بالملم: يُكشف تلقائياً ويحدد المقياس")
    ap.add_argument("--out", type=Path, default=Path("photo_out"))
    a = ap.parse_args()
    ppm = a.px_per_mm
    if a.sticker_mm:
        from core.calibration.sticker import sticker_scale
        img = cv2.imread(str(a.photo), cv2.IMREAD_GRAYSCALE)
        st = sticker_scale(img, a.sticker_mm)
        if st is None:
            raise SystemExit("لم يُكشف ملصق دائري مقبول (قطر معروف، داكن على فاتح، مواجه للكاميرا). مرّر --px-per-mm يدوياً أو أعد التصوير.")
        ppm = st.px_per_mm
        print(f"sticker: {st.diameter_px:.1f} px = {a.sticker_mm} mm -> {ppm:.2f} px/mm (axis ratio {st.axis_ratio:.3f})")
    d = run(a.photo, a.weights, ppm, a.out)
    for k, v in d["eyes"].items():
        print(k, "ok" if v["ok"] else f"REFUSED: {v['reason']}", v.get("vector_px") or "")
    pd = d.get("ptosis_decision")
    if pd:
        print("ptosis:", pd["decision"], pd.get("mrd1_mm"), "asym", pd.get("asymmetry_mm"), "|", "; ".join(pd["reasons"]))
