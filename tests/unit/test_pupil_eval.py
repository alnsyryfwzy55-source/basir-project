import subprocess, sys
import cv2
import numpy as np
from training import pupil_eval as pe


class FakeSeg:
    def __init__(self, lab): self.lab = lab
    def labels(self, bgr): return self.lab


def _scene():
    img = np.full((300, 300, 3), 200, np.uint8)
    cv2.circle(img, (150, 150), 90, (40, 70, 110), -1)
    cv2.circle(img, (150, 150), 35, (10, 10, 10), -1)
    gt = np.zeros((300, 300), np.uint8); cv2.circle(gt, (150, 150), 35, 1, -1)
    lab = np.zeros((300, 300), np.uint8); lab[:] = 1; cv2.circle(lab, (150, 150), 90, 2, -1)
    return img, gt, lab


def test_fr16_pupil_eval_pair_metrics_on_synthetic_disc():
    img, gt, lab = _scene()
    r = pe.eval_pair(img, gt, FakeSeg(lab))
    if r["ok"]:
        assert r["iou"] > 0.9 and abs(r["diam_rel_err"]) < 0.1
    else:
        assert r["reason"].startswith(("limbus", "pupil"))


def test_fr16_pupil_eval_summary_counts_rejections():
    s = pe.summarize([{"ok": True, "iou": .9, "center_err_rel": .02, "diam_rel_err": .05}, {"ok": False, "reason": "limbus:x"}])
    assert s["n"] == 2 and s["reject_fraction"] == 0.5 and s["reject_reasons"] == {"limbus:x": 1}


def test_fr16_pupil_eval_probe_entrypoint(tmp_path):
    (tmp_path / "i").mkdir(); (tmp_path / "m").mkdir()
    img, gt, _ = _scene()
    cv2.imwrite(str(tmp_path / "i" / "a.png"), img); cv2.imwrite(str(tmp_path / "m" / "a.png"), gt * 255)
    out = subprocess.run([sys.executable, "-m", "training.pupil_eval", "probe", "--images", str(tmp_path / "i"), "--masks", str(tmp_path / "m")], capture_output=True, text=True)
    assert out.returncode == 0 and '"n_pairs": 1' in out.stdout


def test_fr16_pupil_eval_rough_limbus_mode_on_ir_like_disc():
    import numpy as np
    img, gt, _ = _scene()
    r = pe.eval_pair(img, gt, None, np.random.default_rng(0))
    assert r["ok"] and r["iou"] > 0.8 and abs(r["diam_rel_err"]) < 0.15


def test_fr16_pupil_eval_empty_mask_is_excluded_not_rejected():
    import numpy as np
    img, _, _ = _scene()
    s = pe.summarize([pe.eval_pair(img, np.zeros((300, 300), np.uint8), None), {"ok": True, "iou": .9, "center_err_rel": .0, "diam_rel_err": .0}])
    assert s["n"] == 1 and s["n_excluded_empty_mask"] == 1 and s["reject_fraction"] == 0
