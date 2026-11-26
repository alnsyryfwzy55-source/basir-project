"""معايرة MRD1 المتنبَّأ مقابل اليدوي بتحقق متقاطع على مستوى الشخص (ADR-29؛ أرقام فقط من ptosis_eval_eyes.csv).

السؤال: هل تقدير E[يدوي | متنبَّأ، تغطية متنبَّأة] أدق من المتنبَّأ وحده، وهل يحسّن استرجاع MRD1 ≤ 2 ملم دون رفع الإيجابيات الكاذبة؟
الانحياز «حسب الحقيقة» (خطأ مقابل MRD اليدوي) يتضمن أثر الانكماش نحو الوسط ولا يصلح تصحيحاً مباشراً؛ المعيار الصحيح هو المعايرة بشرط القيمة المقاسة، والتحقق بمجموعات أشخاص منفصلة.
لا تُستعمل عمود `cover` (محسوب من القناع اليدوي: تسرّب)؛ فقط `cover_pred`.

    python -m training.ptosis_bias_fit ptosis_eval_eyes.csv [--mrd-col mrd_known] [--cover-col cover_pred] [--folds 5]
"""
from __future__ import annotations

import argparse
import csv
import json

import numpy as np


def load(path, mrd_col, cover_col):
    rows = []
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            try:
                y, x = float(r["mrd_manual"]), float(r[mrd_col])
                c = float(r[cover_col]) if cover_col else None
            except (ValueError, KeyError, TypeError):
                continue
            rows.append((r["group"], y, x, c))
    return rows


def design(x, c):
    cols = [x, np.ones_like(x)]
    if c is not None:
        cols.insert(1, c)
    return np.stack(cols, 1)


def cv_predict(groups, y, x, c, folds, seed=0):
    ug = np.array(sorted(set(groups)))
    rng = np.random.default_rng(seed)
    rng.shuffle(ug)
    fold_of = {g: i % folds for i, g in enumerate(ug)}
    f = np.array([fold_of[g] for g in groups])
    pred = np.full(len(y), np.nan)
    for k in range(folds):
        tr, te = f != k, f == k
        A = design(x[tr], None if c is None else c[tr])
        sol, *_ = np.linalg.lstsq(A, y[tr], rcond=None)
        pred[te] = design(x[te], None if c is None else c[te]) @ sol
    return pred


def stats(y, p, thr=2.0):
    e = p - y
    low = y <= thr
    return {"bias": float(e.mean()), "sd": float(e.std()), "mae": float(np.abs(e).mean()),
            "recall_le_thr": float((p[low] <= thr).mean()) if low.any() else None, "n_le_thr": int(low.sum()),
            "false_pos": int(((p <= thr) & ~low).sum()), "n": int(len(y))}


def run(path, mrd_col="mrd_known", cover_col="cover_pred", folds=5):
    rows = load(path, mrd_col, cover_col)
    if len(rows) < 50:
        return {"error": f"only {len(rows)} usable rows"}
    g = [r[0] for r in rows]
    y, x = np.array([r[1] for r in rows]), np.array([r[2] for r in rows])
    c = np.array([r[3] for r in rows]) if cover_col else None
    out = {"raw": stats(y, x), "calibrated_mrd_only": stats(y, cv_predict(g, y, x, None, folds))}
    if c is not None:
        out["calibrated_mrd_plus_cover"] = stats(y, cv_predict(g, y, x, c, folds))
    bins = [(0, 10), (10, 25), (25, 40), (40, 101)]
    if c is not None:
        pc = cv_predict(g, y, x, c, folds)
        out["by_cover_pred"] = {f"{a}-{b}%": {"raw": stats(y[m], x[m]), "calibrated": stats(y[m], pc[m])}
                                for a, b in bins for m in [(c * 100 >= a) & (c * 100 < b)] if m.sum() >= 20}
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--mrd-col", default="mrd_known")
    ap.add_argument("--cover-col", default="cover_pred")
    ap.add_argument("--folds", type=int, default=5)
    a = ap.parse_args()
    print(json.dumps(run(a.csv, a.mrd_col, a.cover_col or None, a.folds), indent=1))
