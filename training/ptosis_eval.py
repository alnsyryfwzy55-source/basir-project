"""تقييم قياس حافة الجفن وMRD1 (بديل مركز الحوف) على أقنعة Periorbital اليدوية (E2 في docs/disease_registry.md). بلا صور في المخرجات.

ثلاثة أسئلة:
1) نموذجية البيانات: توزيع MRD1 المأخوذ من **الأقنعة اليدوية** (بلا أي نموذج) لكل المصدر: مدى طبيعي واقعي لوجوه مصوّرة (ليس سريرياً).
2) خطأ التقسيم: MRD1 من القناع **المتنبَّأ** مقابل القناع اليدوي بالخوارزمية الهندسية نفسها (core/modules/ptosis.measure_lids_from_limbus)، بمقياس معروف،
   وبمقياس يُقدَّر من القزحية المتنبَّأة (كما في التشغيل).
3) اتفاق التعريفين: تعريفنا (مركز الحوف المطابَق) مقابل تعريف حزمة periorbital_package (مركز كتلة القزحية، مقياس 11.71 ÷ عرض القزحية).
القياس بالملم بمقياس قطر القزحية السكاني (5.9 نصف قطر)، فكل رقم يحمل عدم يقين المقياس (نحو 4%). لا حقيقة سريرية؛ المرجع تعليم يدوي.
"""
from __future__ import annotations

import math

import numpy as np

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.modules.ptosis import OPEN_LABELS, measure_lids_from_limbus
from core.perception.postprocess import IRIS, keep_largest

R_MM = 5.9
PKG_IRIS_MM = 11.71
COVER_BINS = [(0.0, 0.10, "0-10%"), (0.10, 0.25, "10-25%"), (0.25, 0.40, "25-40%"), (0.40, 1.01, ">=40%")]
B = 2000
SEED = 1234


def _limbus_list(lim):
    return [*lim.center, *lim.axes, lim.angle_deg]


def _pkg_mrd1(lab: np.ndarray):
    """تعريف الحزمة: مركز كتلة القزحية إلى أعلى فتحة مفتوحة في عمود المركز، المقياس 11.71 ملم ÷ عرض القزحية."""
    iris = keep_largest(lab == IRIS)
    ys, xs = np.nonzero(iris)
    if len(xs) < 100:
        return None
    cy, cx = float(ys.mean()), float(xs.mean())
    width = float(xs.max() - xs.min() + 1)
    is_open = np.isin(lab, OPEN_LABELS)
    col = is_open[:, int(round(cx))]
    y = int(round(cy))
    if not col[y]:
        return None
    up = y
    while up > 0 and col[up - 1]:
        up -= 1
    return (cy - (up - 0.5)) / (width / PKG_IRIS_MM)


def _cover_from(lab: np.ndarray, lim) -> float:
    iris_area = float(keep_largest(lab == IRIS).sum())
    return float(np.clip(1.0 - iris_area / (math.pi * lim.axes[0] * lim.axes[1]), 0.0, 1.0))


def manual_eye(lab: np.ndarray) -> dict:
    """قياسات من القناع اليدوي: مقياس، MRD1، تغطية الجفن للقزحية، وتعريف الحزمة."""
    out = {"ok": False}
    try:
        lim = fit_limbus_from_labels(lab)
    except MeasureError as e:
        return {**out, "reason": f"limbus: {str(e)[:60]}"}
    ppm = float(np.mean(lim.axes)) / R_MM
    m = measure_lids_from_limbus(lab, _limbus_list(lim), ppm)
    iris_area = float(keep_largest(lab == IRIS).sum())
    full = math.pi * lim.axes[0] * lim.axes[1]
    out.update(ppm=ppm, limbus=_limbus_list(lim), cover=float(np.clip(1.0 - iris_area / full, 0.0, 1.0)), pkg_mrd1_mm=_pkg_mrd1(lab))
    if not m.ok:
        return {**out, "reason": f"lid: {m.reason}"}
    return {**out, "ok": True, "mrd1_mm": float(m.mrd1_mm)}


def predicted_eye(lab_pred: np.ndarray, ppm_known: float) -> dict:
    """MRD1 من القناع المتنبَّأ: (أ) بمقياس معروف من اليدوي، (ب) بمقياس من القزحية المتنبَّأة نفسها."""
    out = {"known": None, "e2e": None, "cover_pred": None, "cover_pred_e2e": None, "reasons": []}
    try:
        lim = fit_limbus_from_labels(lab_pred, expected_radius_px=R_MM * ppm_known)
        out["cover_pred"] = _cover_from(lab_pred, lim)                 # من القناع المتنبَّأ (لا اليدوي): متاحة وقت التشغيل
        m = measure_lids_from_limbus(lab_pred, _limbus_list(lim), ppm_known)
        out["known"] = float(m.mrd1_mm) if m.ok else None
        if not m.ok:
            out["reasons"].append("known:lid:" + m.reason)
    except MeasureError as e:
        out["reasons"].append("known:limbus:" + str(e)[:40])
    try:
        lim2 = fit_limbus_from_labels(lab_pred)
        out["cover_pred_e2e"] = _cover_from(lab_pred, lim2)
        ppm2 = float(np.mean(lim2.axes)) / R_MM
        m2 = measure_lids_from_limbus(lab_pred, _limbus_list(lim2), ppm2)
        out["e2e"] = float(m2.mrd1_mm) if m2.ok else None
        if not m2.ok:
            out["reasons"].append("e2e:lid:" + m2.reason)
    except MeasureError as e:
        out["reasons"].append("e2e:limbus:" + str(e)[:40])
    return out


def cover_label(c: float) -> str:
    return next(n for lo, hi, n in COVER_BINS if lo <= c < hi)


def _stats(err: np.ndarray) -> dict:
    if len(err) < 3:
        return {"n": int(len(err))}
    return {"n": int(len(err)), "bias": float(err.mean()), "sd": float(err.std(ddof=1)), "loa": [float(err.mean() - 1.96 * err.std(ddof=1)), float(err.mean() + 1.96 * err.std(ddof=1))],
            "mae": float(np.abs(err).mean()), "within_0.5mm": float((np.abs(err) <= 0.5).mean()), "within_1.0mm": float((np.abs(err) <= 1.0).mean())}


def _person_boot(groups, err, fn, seed=SEED, b=B):
    by = {}
    for g, e in zip(groups, err):
        by.setdefault(g, []).append(e)
    ids = list(by)
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(b):
        pick = rng.integers(0, len(ids), len(ids))
        vals.append(fn(np.array([x for i in pick for x in by[ids[i]]])))
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))]


def agreement(rows: list[dict], a: str, b: str) -> dict:
    """a − b على العيون التي لها القياسان، مع فاصل 95% بإعادة العينة على مستوى الشخص."""
    ok = [r for r in rows if r.get(a) is not None and r.get(b) is not None]
    err = np.array([r[a] - r[b] for r in ok])
    out = _stats(err)
    if len(err) >= 30:
        g = [r["group"] for r in ok]
        out["bias_ci95"] = _person_boot(g, err, np.mean)
        out["mae_ci95"] = _person_boot(g, err, lambda x: np.abs(x).mean())
        out["within_0.5mm_ci95"] = _person_boot(g, err, lambda x: (np.abs(x) <= 0.5).mean())
        out["pearson_r"] = float(np.corrcoef([r[a] for r in ok], [r[b] for r in ok])[0, 1])
    return out


def describe(values) -> dict:
    v = np.array([x for x in values if x is not None], float)
    if len(v) == 0:
        return {"n": 0}
    return {"n": int(len(v)), "mean": float(v.mean()), "sd": float(v.std(ddof=1)), "p5": float(np.percentile(v, 5)), "p50": float(np.percentile(v, 50)), "p95": float(np.percentile(v, 95)),
            "frac_le_2mm": float((v <= 2.0).mean()), "frac_le_3mm": float((v <= 3.0).mean())}


def summarize(manual_rows: list[dict], eval_rows: list[dict]) -> dict:
    """manual_rows: كل العيون (قياسات يدوية فقط). eval_rows: عيون قسم التقييم (يدوي ومتنبَّأ)."""
    out = {"manual_all": {"n_eyes": len(manual_rows), "measured_fraction": float(np.mean([r["mrd_manual"] is not None for r in manual_rows])),
                          "mrd1_mm": describe([r["mrd_manual"] for r in manual_rows]),
                          "by_source": {s: describe([r["mrd_manual"] for r in manual_rows if r["source"] == s]) for s in sorted({r["source"] for r in manual_rows})},
                          "cover": {c: describe([r["mrd_manual"] for r in manual_rows if r["cover"] is not None and cover_label(r["cover"]) == c]) for _, _, c in COVER_BINS},
                          "definition_agreement_ours_minus_package": agreement([{**r, "pkg": r.get("pkg")} for r in manual_rows], "mrd_manual", "pkg")}}
    ev = {"n_eyes": len(eval_rows), "refusal": {k: float(np.mean([r[k] is None for r in eval_rows])) for k in ("mrd_manual", "mrd_known", "mrd_e2e")},
          "pred_known_scale_minus_manual": agreement(eval_rows, "mrd_known", "mrd_manual"), "pred_e2e_minus_manual": agreement(eval_rows, "mrd_e2e", "mrd_manual"), "by_source": {}, "by_cover": {}}
    for s in sorted({r["source"] for r in eval_rows}):
        ev["by_source"][s] = agreement([r for r in eval_rows if r["source"] == s], "mrd_known", "mrd_manual")
    for _, _, c in COVER_BINS:
        sub = [r for r in eval_rows if r["cover"] is not None and cover_label(r["cover"]) == c]
        ev["by_cover"][c] = agreement(sub, "mrd_known", "mrd_manual")
    thr = [r for r in eval_rows if r["mrd_known"] is not None and r["mrd_manual"] is not None]
    if thr:
        tp = sum(1 for r in thr if r["mrd_manual"] <= 2.0 and r["mrd_known"] <= 2.0)
        fn = sum(1 for r in thr if r["mrd_manual"] <= 2.0 and r["mrd_known"] > 2.0)
        fp = sum(1 for r in thr if r["mrd_manual"] > 2.0 and r["mrd_known"] <= 2.0)
        ev["threshold_2mm_agreement"] = {"manual_le_2mm": tp + fn, "recall": tp / (tp + fn) if tp + fn else None, "false_positive": fp, "n": len(thr)}
    out["eval"] = ev
    return out


def run_dataset(manifest: dict, splits: dict, seg_labels, eval_split: str = "val", limit: int | None = None, progress=None):
    """يمرّ على كل الأزواج: قياس يدوي لكل العيون، وتنبؤ ومقارنة لعيون قسم التقييم فقط. seg_labels(patch_bgr) → خريطة فئات (0 خلفية، 1 صلبة، 2 قزحية، 3 جفن).
    لا تمرّر قسم الاختبار المقفل (قاعدة 8): الافتراضي التحقق، وهو مستعمل لاختيار النموذج فأرقامه متفائلة قليلاً."""
    import cv2

    from training import periorbital_data as pdata
    eval_ids = set(splits[eval_split])
    manual_rows, eval_rows = [], []
    for k, r in enumerate(manifest["kept"]):
        if limit is not None and len(manual_rows) >= limit:
            break
        msk = pdata.LUT[pdata.read_mask(r["mask"])]
        mid = msk.shape[1] // 2
        img = None
        for side, sl in (("L", slice(0, mid)), ("R", slice(mid, msk.shape[1]))):
            stem = r["stem"]
            lab = msk[:, sl]
            m = manual_eye(lab)
            src = "CFD" if stem.endswith("_cfd") else "CelebAMask-HQ"
            base = {"stem": stem, "side": side, "source": src, "group": r["group"], "cover": m.get("cover"), "mrd_manual": m.get("mrd1_mm"), "pkg": m.get("pkg_mrd1_mm"),
                    "reason_manual": None if m["ok"] else m.get("reason")}
            manual_rows.append(base)
            if f"{stem}|{side}" in eval_ids:
                if img is None:
                    img = cv2.imread(r["image"], cv2.IMREAD_COLOR)
                known = e2e = cover_pred = cover_pred_e2e = None
                reasons = []
                if m["ok"]:
                    p = predicted_eye(seg_labels(img[:, sl]), m["ppm"])
                    known, e2e, reasons = p["known"], p["e2e"], p["reasons"]
                    cover_pred, cover_pred_e2e = p["cover_pred"], p["cover_pred_e2e"]
                eval_rows.append({**base, "mrd_known": known, "mrd_e2e": e2e, "cover_pred": cover_pred, "cover_pred_e2e": cover_pred_e2e, "reasons": ";".join(reasons)})
        if progress and k % 200 == 0:
            progress(k, len(manifest["kept"]))
    return manual_rows, eval_rows
