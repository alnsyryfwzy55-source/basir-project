"""تشخيص سبب رفض قياس MRD1 من الأقنعة اليدوية (تقرير التشغيل الخارجي: 67% رفض، 93% منها في CelebAMask-HQ مقابل 4% في CFD). أرقام فقط، بلا صور.

لكل عين (قناع يدوي): مساحات الفئات، قطر القزحية المرئي بالبكسل، عدد نقاط الحوف المقبولة وسبب الفشل، ونسب جوار حدّ القزحية (صلبة، جفن، خلفية، متجاهَل).
الفرضيات: (ف1) الصلبة غير معلَّمة أو ضئيلة في أقنعة CelebA فلا نقاط حوف؛ (ف2) دقة الرقعة منخفضة؛ (ف3) القزحية ملاصقة لحافة الصورة؛ (ف4) أخرى.
"""
from __future__ import annotations

import csv

import cv2
import numpy as np

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import limbus_points
from core.perception.postprocess import IRIS, LID, SCLERA, keep_largest

IGN = 255


def _frac_near(boundary: np.ndarray, mask: np.ndarray, near: int = 3) -> float:
    if boundary.sum() == 0:
        return float("nan")
    k = np.ones((2 * near + 1, 2 * near + 1), np.uint8)
    d = cv2.dilate(mask.astype(np.uint8), k) > 0
    return float((boundary & d).sum() / boundary.sum())


def diagnose_eye(lab: np.ndarray) -> dict:
    h, w = lab.shape
    iris = keep_largest(lab == IRIS)
    out = {"h": h, "w": w, "iris_area": int(iris.sum()), "sclera_area": int((lab == SCLERA).sum()), "lid_area": int((lab == LID).sum()), "bg_area": int((lab == 0).sum()),
           "ignore_area": int((lab == IGN).sum())}
    out["iris_diam_px"] = float(2 * np.sqrt(out["iris_area"] / np.pi)) if out["iris_area"] else 0.0
    out["sclera_to_iris"] = out["sclera_area"] / max(out["iris_area"], 1)
    ys, xs = np.nonzero(iris)
    out["iris_touches_border"] = bool(len(xs) and (xs.min() == 0 or ys.min() == 0 or xs.max() == w - 1 or ys.max() == h - 1))
    if out["iris_area"] >= 100:
        u8 = iris.astype(np.uint8)
        boundary = iris & ~(cv2.erode(u8, np.ones((3, 3), np.uint8), borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0)
        out["boundary_px"] = int(boundary.sum())
        out["adj_sclera"] = _frac_near(boundary, lab == SCLERA)
        out["adj_lid"] = _frac_near(boundary, lab == LID)
        out["adj_bg"] = _frac_near(boundary, lab == 0)
        out["adj_ignore"] = _frac_near(boundary, lab == IGN)
    try:
        out["n_limbus_pts"] = int(len(limbus_points(lab)))
        out["failure"] = ""
    except MeasureError as e:
        out["n_limbus_pts"] = 0
        out["failure"] = str(e)[:60]
    return out


def run(manifest: dict, limit: int | None = None) -> list[dict]:
    from training import periorbital_data as pdata
    rows = []
    for r in manifest["kept"]:
        if limit is not None and len(rows) >= limit:
            break
        msk = pdata.LUT[pdata.read_mask(r["mask"])]
        mid = msk.shape[1] // 2
        for side, sl in (("L", slice(0, mid)), ("R", slice(mid, msk.shape[1]))):
            d = diagnose_eye(msk[:, sl])
            rows.append({"stem": r["stem"], "side": side, "source": "CFD" if r["stem"].endswith("_cfd") else "CelebAMask-HQ", **d})
    return rows


def _pct(v):
    v = np.array([x for x in v if x == x], float)
    if len(v) == 0:
        return {}
    return {"n": int(len(v)), "p5": float(np.percentile(v, 5)), "p25": float(np.percentile(v, 25)), "p50": float(np.percentile(v, 50)), "p75": float(np.percentile(v, 75)), "p95": float(np.percentile(v, 95))}


def summarize(rows: list[dict]) -> dict:
    out = {}
    for src in sorted({r["source"] for r in rows}):
        sub = [r for r in rows if r["source"] == src]
        fail = [r for r in sub if r["failure"]]
        ok = [r for r in sub if not r["failure"]]
        out[src] = {"n_eyes": len(sub), "limbus_fail_fraction": len(fail) / len(sub), "iris_touches_border_fraction": float(np.mean([r["iris_touches_border"] for r in sub])),
                    "image_size_px": {"h": _pct([r["h"] for r in sub]), "w": _pct([r["w"] for r in sub])},
                    "iris_diam_px": _pct([r["iris_diam_px"] for r in sub]), "sclera_to_iris_area": _pct([r["sclera_to_iris"] for r in sub]),
                    "fail": {k: _pct([r.get(k, float("nan")) for r in fail]) for k in ("n_limbus_pts", "adj_sclera", "adj_lid", "adj_bg", "adj_ignore", "iris_diam_px", "sclera_to_iris")},
                    "ok": {k: _pct([r.get(k, float("nan")) for r in ok]) for k in ("n_limbus_pts", "adj_sclera", "adj_lid", "adj_bg", "adj_ignore", "iris_diam_px", "sclera_to_iris")}}
    return out


def write_csv(rows, path):
    cols = ["stem", "side", "source", "h", "w", "iris_diam_px", "sclera_to_iris", "iris_touches_border", "boundary_px", "adj_sclera", "adj_lid", "adj_bg", "adj_ignore", "n_limbus_pts", "failure"]
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k) for k in cols})
