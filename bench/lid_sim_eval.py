"""خط أساس نموذج التقسيم على تدلٍّ محاكى (صور حقيقية + training/lid_simulator): MRD1 المقاس مقابل الحقيقة المرجعية.

    python -m bench.lid_sim_eval --weights model_best.pt img1.jpg img2.jpg ...

محاكاة لا مرضى، وليست دليل بوابة. الصورة تُقسم عند المنتصف إلى عينين؛ تُستعمل أعين قُبل قياسها الأصلي (لها لمعة) فقط.
"""
import argparse

import cv2
import numpy as np
from core.perception.segmenter import Segmenter
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.modules.eye_frame import measure_eye, POPULATION_LIMBUS_RADIUS_MM
from core.modules.ptosis import measure_lids, measure_lids_relaxed
from training.lid_simulator import lower_upper_lid
ap=argparse.ArgumentParser(); ap.add_argument("--weights", required=True); ap.add_argument("images", nargs="+"); a=ap.parse_args()
seg=Segmenter(a.weights)
rows={}
for f in a.images:
    img=cv2.imread(f); W=img.shape[1]
    for n,sl in (("L",slice(0,W//2)),("R",slice(W//2,W))):
        p=img[:,sl]; lab0=seg.labels(p)
        try: ppm=float(np.mean(fit_limbus_from_labels(lab0).axes))/POPULATION_LIMBUS_RADIUS_MM
        except Exception: continue
        e0=measure_eye(cv2.cvtColor(p,cv2.COLOR_BGR2GRAY),lab0,ppm)
        if not e0.ok: continue                                      # نحتاج لمعة أصلية لتعريف الحقيقة
        gx,gy=e0.glint
        for c in (0.0,0.15,0.3,0.45):
            s=lower_upper_lid(p,lab0,c)
            truth=(gy-s.margin_y[int(round(gx))])/ppm                # MRD1 الحقيقي (الجفن المنزلق، اللمعة ثابتة)
            lab=seg.labels(s.image)
            g=cv2.cvtColor(s.image,cv2.COLOR_BGR2GRAY)
            e=measure_eye(g,lab,ppm)
            path="glint"
            if e.ok:
                m=measure_lids(lab,e.glint,ppm)
            else:
                m=measure_lids_relaxed(lab,ppm); path="proxy"
            rows.setdefault(c,[]).append((f+n,truth,(m.mrd1_mm if m.ok else None),path,m.reason[:30] if not m.ok else ""))
for c,r in rows.items():
    ok=[(a[1],a[2]) for a in r if a[2] is not None]
    err=[abs(t-m) for t,m in ok]
    print(f"cover {c}: n={len(r)} measured={len(ok)} refused={len(r)-len(ok)} proxy={sum(1 for a in r if a[3]=='proxy' and a[2] is not None)} "
          f"|err| median={np.median(err):.2f} max={max(err):.2f} mm; truth range {min(a[1] for a in r):.1f}..{max(a[1] for a in r):.1f}")
    for a in r:
        if a[2] is None or abs(a[1]-a[2])>0.6: print("   ",a)
