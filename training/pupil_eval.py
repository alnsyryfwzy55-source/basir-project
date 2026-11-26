"""تقييم تثبيت الحدقة (core.geometry.pupil.fit_pupil) مقابل أقنعة حدقة يدوية (ADR-20؛ E2 للحدقة، أرقام فقط).

لا ملم هنا (لا مقياس معروف): المقاييس نسبية. الحوف يأتي من نموذج التقسيم لدينا؛ العين التي يفشل فيها الحوف أو الحدقة تُحصى رفضاً ولا تُحذف.
المقاييس لكل عين: IoU بين القطع المطابَق والقناع، إزاحة المركز كنسبة من قطر القناع المكافئ، خطأ القطر النسبي (قطر مكافئ للمساحة)، وأسباب الرفض.
لا يُستخدم تقسيم اختبار مقفل؛ المجموعة الخارجية كلها تقييم لا تدريب.

    python -m training.pupil_eval probe --images DIR --masks DIR
    python -m training.pupil_eval run --images DIR --masks DIR --model model_best_1.onnx --out out.json [--mask-channel 2] [--limit N]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.geometry.pupil import fit_pupil

EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}


def pair_files(images: Path, masks: Path) -> list[tuple[Path, Path]]:
    by_stem = {p.stem: p for p in sorted(masks.rglob("*")) if p.suffix.lower() in EXTS}
    out = []
    for p in sorted(images.rglob("*")):
        if p.suffix.lower() not in EXTS:
            continue
        for key in (p.stem, p.stem + "_mask", p.stem + "_label", p.stem.replace("image", "mask")):
            if key in by_stem:
                out.append((p, by_stem[key]))
                break
    return out


def read_mask(path: Path, channel: int | None) -> np.ndarray:
    m = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if m is None:
        raise ValueError(f"unreadable mask {path}")
    if m.ndim == 3:
        m = m[..., channel if channel is not None else min(2, m.shape[2] - 1)]
    return (m > 127).astype(np.uint8)


def ellipse_mask(shape, center, axes, angle_deg) -> np.ndarray:
    m = np.zeros(shape, np.uint8)
    cv2.ellipse(m, (int(round(center[0] * 16)), int(round(center[1] * 16))), (int(round(axes[0] * 16)), int(round(axes[1] * 16))), float(angle_deg), 0, 360, 1, -1, shift=4)
    return m


def rough_limbus(gt: np.ndarray, rng) -> tuple:
    """حوف تقريبي «شبه مثالي» حين لا يصلح نموذج الضوء المرئي (مجموعة الأشعة تحت الحمراء): مركز القناع مع إزاحة عشوائية ±8% ونصف قطر = نسبة عشوائية 2.2–3.5 من نصف قطر الحدقة.
    يختبر تثبيت حافة الحدقة وحده (لا السلسلة كاملة)؛ تُبلَّغ النتيجة بهذه الصفة."""
    ys, xs = np.nonzero(gt)
    rp = float(np.sqrt(gt.sum() / np.pi))
    R = rp * float(rng.uniform(2.2, 3.5))
    c = (float(xs.mean() + rng.uniform(-0.08, 0.08) * R), float(ys.mean() + rng.uniform(-0.08, 0.08) * R))
    return c, (R, R)


def eval_pair(img: np.ndarray, gt: np.ndarray, seg=None, rng=None) -> dict:
    gt_area = float(gt.sum())
    if gt_area < 20:
        return {"ok": False, "reason": "mask_empty", "excluded": True}
    if seg is None:                                                  # وضع الحوف التقريبي
        lim_center, lim_axes = rough_limbus(gt, rng or np.random.default_rng(0))
        lim = type("L", (), {"center": lim_center, "axes": lim_axes})()
    else:
        bgr = img if img.ndim == 3 else cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
        try:
            lim = fit_limbus_from_labels(seg.labels(bgr))
        except MeasureError as e:
            return {"ok": False, "reason": "limbus:" + str(e)[:40]}
    try:
        pf = fit_pupil(img, lim.center, lim.axes)
    except MeasureError as e:
        return {"ok": False, "reason": "pupil:" + str(e)[:40]}
    pm = ellipse_mask(gt.shape, pf.center, pf.axes, pf.angle_deg)
    inter, union = float((pm & gt).sum()), float((pm | gt).sum())
    ys, xs = np.nonzero(gt)
    d_gt = 2 * np.sqrt(gt_area / np.pi)
    return {"ok": True, "iou": inter / union, "center_err_rel": float(np.hypot(xs.mean() - pf.center[0], ys.mean() - pf.center[1]) / d_gt),
            "diam_rel_err": float((pf.diameter_px - d_gt) / d_gt)}


def pct(a, qs=(5, 25, 50, 75, 95)):
    a = np.asarray(a, float)
    return {"n": int(a.size), **{f"p{q}": float(np.percentile(a, q)) for q in qs}} if a.size else {"n": 0}


def summarize(rows: list[dict]) -> dict:
    excluded = sum(1 for r in rows if r.get("excluded"))
    rows = [r for r in rows if not r.get("excluded")]                # قناع فارغ (رمش/غياب العين) لا يُحسب رفضاً بل يُبلَّغ منفصلاً
    ok = [r for r in rows if r["ok"]]
    reasons: dict[str, int] = {}
    for r in rows:
        if not r["ok"]:
            reasons[r["reason"]] = reasons.get(r["reason"], 0) + 1
    d = np.array([r["diam_rel_err"] for r in ok])
    return {"n_excluded_empty_mask": excluded, "n": len(rows), "n_ok": len(ok), "reject_fraction": 1 - len(ok) / max(len(rows), 1), "reject_reasons": reasons,
            "iou": pct([r["iou"] for r in ok]), "center_err_rel": pct([r["center_err_rel"] for r in ok]),
            "diam_rel_err": pct(d), "diam_rel_bias": float(d.mean()) if d.size else None,
            "diam_rel_abs_err": pct(np.abs(d)), "frac_diam_within_10pct": float((np.abs(d) <= 0.10).mean()) if d.size else None}


def probe(images: Path, masks: Path) -> dict:
    pairs = pair_files(images, masks)
    info = {"n_images": sum(1 for p in images.rglob("*") if p.suffix.lower() in EXTS), "n_pairs": len(pairs), "samples": []}
    for im, mk in pairs[:5]:
        a, m = cv2.imread(str(im), cv2.IMREAD_UNCHANGED), cv2.imread(str(mk), cv2.IMREAD_UNCHANGED)
        info["samples"].append({"image": im.name, "image_shape": list(a.shape), "mask_shape": list(m.shape),
                                "mask_unique_per_channel": [np.unique(m if m.ndim == 2 else m[..., c]).tolist()[:8] for c in range(1 if m.ndim == 2 else m.shape[2])]})
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["probe", "run"])
    ap.add_argument("--images", required=True)
    ap.add_argument("--masks", required=True)
    ap.add_argument("--model")
    ap.add_argument("--out", default="pupil_eval_out.json")
    ap.add_argument("--mask-channel", type=int)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--limbus", choices=["segmenter", "rough"], default="segmenter", help="rough: حوف تقريبي من القناع (للأشعة تحت الحمراء)")
    ap.add_argument("--stems-file", help="ملف نصي بأسماء (بلا امتداد) الصور المراد تقييمها، سطر لكل اسم (مثلاً صور البشر فقط)")
    a = ap.parse_args()
    if a.cmd == "probe":
        print(json.dumps(probe(Path(a.images), Path(a.masks)), indent=1))
        return
    seg = None
    if a.limbus == "segmenter":
        from core.perception.onnx_segmenter import load_segmenter
        seg = load_segmenter(a.model)
    pairs = pair_files(Path(a.images), Path(a.masks))
    if a.stems_file:
        keep = set(Path(a.stems_file).read_text(encoding="utf-8").split())
        pairs = [p for p in pairs if p[0].stem in keep]
    pairs = pairs[: a.limit]
    rng = np.random.default_rng(1234)
    rows = []
    for im, mk in pairs:
        img = cv2.imread(str(im), cv2.IMREAD_UNCHANGED)
        if img is None:
            rows.append({"ok": False, "reason": "unreadable_image"})
            continue
        if img.ndim == 3 and img.shape[2] == 4:
            img = img[..., :3]
        rows.append(eval_pair(img, read_mask(mk, a.mask_channel), seg, rng))
    res = {"limbus_mode": a.limbus, **summarize(rows)}
    Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
