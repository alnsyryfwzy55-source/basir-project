"""مقارنة عادلة بين نموذجي تقسيم على **الصور المحاكاة نفسها** والأعين نفسها (محاكاة تدلٍّ على صور حقيقية، training/lid_simulator).

    python -m bench.lid_sim_compare --a old.pt --b new.pt img1.jpg img2.jpg ...

القناع المرجعي لتوليد المحاكاة وللحقيقة المرجعية يأتي من النموذج A (ثابت للنموذجين)، فيُقاس B بما يقيسه A على الصور نفسها. نفس الأعين لكلا النموذجين
(تُستبعد العين إن لم تُقِس قبل التنزيل عند أيهما). محاكاة لا مرضى؛ ليست دليل بوابة. عيّنة صغيرة: الفروق تقديرية.
"""
import argparse

import cv2
import numpy as np

from core.geometry.limbus_mask import fit_limbus_from_labels
from core.modules.eye_frame import POPULATION_LIMBUS_RADIUS_MM, measure_eye
from core.modules.ptosis import measure_lids, measure_lids_relaxed
from core.perception.segmenter import Segmenter
from training.lid_simulator import lower_upper_lid


def measure_mrd1(seg, image, ppm):
    lab = seg.labels(image)
    e = measure_eye(cv2.cvtColor(image, cv2.COLOR_BGR2GRAY), lab, ppm)
    m = measure_lids(lab, e.glint, ppm) if e.ok else measure_lids_relaxed(lab, ppm)
    return (m.mrd1_mm if m.ok else None), ("glint" if e.ok else "proxy")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--a", required=True); ap.add_argument("--b", required=True)
    ap.add_argument("images", nargs="+"); a = ap.parse_args()
    A, B = Segmenter(a.a), Segmenter(a.b)
    res = {c: {"A": [], "B": []} for c in (0.15, 0.3, 0.45)}
    used = 0
    for f in a.images:
        img = cv2.imread(f); W = img.shape[1]
        for sl in (slice(0, W // 2), slice(W // 2, W)):
            p = img[:, sl]; labA = A.labels(p)
            try:
                ppm = float(np.mean(fit_limbus_from_labels(labA).axes)) / POPULATION_LIMBUS_RADIUS_MM
            except Exception:
                continue
            eA = measure_eye(cv2.cvtColor(p, cv2.COLOR_BGR2GRAY), labA, ppm)
            eB = measure_eye(cv2.cvtColor(p, cv2.COLOR_BGR2GRAY), B.labels(p), ppm)
            if not (eA.ok and eB.ok):
                continue                                              # العين تدخل إن قاسها النموذجان قبل التنزيل
            used += 1
            gx, gy = eA.glint
            for c in res:
                s = lower_upper_lid(p, labA, c)
                truth = (gy - s.margin_y[int(round(gx))]) / ppm
                for tag, seg in (("A", A), ("B", B)):
                    m, path = measure_mrd1(seg, s.image, ppm)
                    res[c][tag].append((truth, m, path))
    print("eyes used:", used)
    for c, d in res.items():
        for tag in ("A", "B"):
            ok = [(t, m) for t, m, _ in d[tag] if m is not None]
            err = [abs(t - m) for t, m in ok]
            print(f"cover {c} model {tag}: n={len(d[tag])} measured={len(ok)} |err| median={np.median(err):.2f} p90={np.percentile(err, 90):.2f} max={max(err):.2f} mm")


if __name__ == "__main__":
    main()
