"""أثر تغطية الجفن العلوي للقزحية على قياس الحوف/اللمعة وMRD1 (اصطناعي، ضجيج 2 وضبابية 0.8، 4 وضعيات نظر).

    python -m bench.lid_coverage_synthetic

لماذا: بعض الناس طبيعياً جفنهم العلوي يغطي جزءاً أكبر من القزحية (طيات جفنية، أعين ضيقة الشق). يقيس هذا السكربت حدود النظام: خطأ المتجه بالبكسل،
خطأ MRD1 بالملم، وحالات الرفض. اصطناعي فقط: ليس دليل عدالة (NFR-07)، لكنه يحدد أين يبدأ الرفض والتدهور.
"""
import numpy as np

from core.modules.eye_frame import measure_eye
from core.modules.ptosis import measure_lids
from synthetic.eye_model import R_LIMBUS, EyeModel, Lids, geometry, render, render_labels

M = EyeModel()
R_PX = R_LIMBUS * M.px_per_mm
POSES = [(0, 0), (6, -3), (-8, 4), (3, 3)]


def main():
    print("cover  MRD1_true_mm  ok  vec_err_px(max)  mrd1_err_mm(max)  refusals")
    for cu in (0.15, 0.25, 0.30, 0.35, 0.40, 0.45):
        ve, me, fails = [], [], []
        for i, (yaw, pitch) in enumerate(POSES):
            lids = Lids(cover_upper=cu, cover_lower=0.08, lashes=15)
            img, _ = render(M, yaw, pitch, lids=lids, noise_sigma=2.0, blur_sigma=0.8, rng=np.random.default_rng(i))
            lab = render_labels(M, yaw, pitch, lids=lids)
            e = measure_eye(img, lab, M.px_per_mm)
            L, P = geometry(M, yaw, pitch)[:2]
            if not e.ok:
                fails.append(e.reason[:30]); continue
            ve.append(float(np.hypot(*(np.array(e.vector_px) - (np.array(P) - np.array(L))))))
            m = measure_lids(lab, e.glint, M.px_per_mm)
            if not m.ok:
                fails.append(m.reason[:30]); continue
            cx0, cy0 = M.center_px
            up = cy0 - R_PX + cu * 2 * R_PX + lids.curvature * (P[0] - cx0) ** 2 / (2 * R_PX)
            me.append(abs(m.mrd1_mm - (P[1] - up) / M.px_per_mm))
        print(f"{cu:.2f}   {5.9 - 11.8 * cu:5.2f}   {len(ve)}/4  {max(ve, default=float('nan')):.2f}   {max(me, default=float('nan')):.3f}   {fails}")


if __name__ == "__main__":
    main()
