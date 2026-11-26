import cv2
import numpy as np

from training import ptosis_eval as pe


def _eye(cover_px=20, r_iris=40, size=220, cx=110, cy=110):
    lab = np.full((size, size), 3, np.uint8)                          # جفن/جلد
    open_mask = np.zeros_like(lab)
    cv2.ellipse(open_mask, (cx, cy), (95, 50), 0, 0, 360, 1, -1)
    lab[open_mask == 1] = 1                                           # صلبة
    iris = np.zeros_like(lab)
    cv2.circle(iris, (cx, cy), r_iris, 1, -1)
    lab[(iris == 1) & (open_mask == 1)] = 2                           # قزحية
    lab[: cy - r_iris + cover_px, :] = np.where(lab[: cy - r_iris + cover_px, :] != 0, 3, 0)    # جفن علوي يغطي أعلى القزحية
    return lab


def test_manual_eye_measures_known_geometry():
    lab = _eye(cover_px=20, r_iris=40)
    r = pe.manual_eye(lab)
    assert r["ok"]
    expected_px = 110 - (110 - 40 + 20) + 0.5                               # مركز القزحية إلى حافة الجفن (نصف بكسل)
    assert abs(r["mrd1_mm"] * r["ppm"] - expected_px) < 2.0                 # دقة بكسلات قليلة (مطابقة بيضاوية)
    assert 0.1 < r["cover"] < 0.45 and r["pkg_mrd1_mm"] is not None


def test_more_lid_cover_gives_smaller_mrd1_and_more_cover():
    a, b = pe.manual_eye(_eye(cover_px=10)), pe.manual_eye(_eye(cover_px=30))
    assert a["ok"] and b["ok"] and b["mrd1_mm"] < a["mrd1_mm"] and b["cover"] > a["cover"]


def test_refuses_without_iris():
    lab = np.full((200, 200), 3, np.uint8)
    r = pe.manual_eye(lab)
    assert r["ok"] is False and "reason" in r


def test_predicted_equals_manual_when_masks_identical():
    lab = _eye()
    m = pe.manual_eye(lab)
    p = pe.predicted_eye(lab, m["ppm"])
    assert abs(p["known"] - m["mrd1_mm"]) < 0.25 and p["e2e"] is not None


def test_summarize_shapes_and_determinism():
    rng = np.random.default_rng(0)
    rows = []
    for i in range(80):
        m = float(rng.uniform(2.5, 5.5))
        rows.append({"stem": f"s{i}", "side": "L", "source": "CFD" if i % 2 else "CelebAMask-HQ", "group": f"p{i // 2}", "cover": float(rng.uniform(0, 0.5)), "mrd_manual": m,
                     "pkg": m + rng.normal(0, 0.1), "mrd_known": m + rng.normal(0.05, 0.2), "mrd_e2e": m + rng.normal(0, 0.3)})
    rows[3]["mrd_known"] = None
    a, b = pe.summarize(rows, rows), pe.summarize(rows, rows)
    assert a == b
    k = a["eval"]["pred_known_scale_minus_manual"]
    assert k["n"] == 79 and abs(k["bias"]) < 0.1 and k["bias_ci95"][0] < k["bias"] < k["bias_ci95"][1]
    assert set(a["eval"]["by_source"]) == {"CFD", "CelebAMask-HQ"} and "frac_le_2mm" in a["manual_all"]["mrd1_mm"]


def test_run_dataset_end_to_end_with_perfect_segmenter(tmp_path):
    from training import periorbital_data as pdata
    d = tmp_path / "combined_final_data"
    (d / pdata.IMG_SUB).mkdir(parents=True)
    (d / pdata.MASK_SUB).mkdir(parents=True)
    rng = np.random.default_rng(0)
    groups = {}
    inv = {1: 2, 2: 3, 3: 5, 0: 0}                                        # فئاتنا ← رموز القناع الأصلية
    for i in range(70):
        la, lb = _eye(cover_px=int(rng.integers(5, 30))), _eye(cover_px=int(rng.integers(5, 30)))
        lab = np.hstack([la, lb])
        raw = np.vectorize(inv.get)(lab).astype(np.uint8)
        stem = f"{i}_cfd" if i % 2 else f"{i}_celeb_crop_celeb"
        img = np.clip(rng.integers(60, 200, (220, 440, 3)) + i, 0, 255).astype(np.uint8)
        cv2.imwrite(str(d / pdata.IMG_SUB / f"{stem}.jpg"), img)
        cv2.imwrite(str(d / pdata.MASK_SUB / f"{stem}.png"), raw)
        groups[stem] = f"person{i}"
    man = pdata.build_manifest(d, groups, expected_pairs=None)
    splits = pdata.make_splits(man, seed=1234)
    assert len(splits["val"]) > 0
    # قناع «مثالي»: يعيد القناع اليدوي نفسه (نحدده من الصورة بمفتاح المحتوى)
    lookup = {}
    for r in man["kept"]:
        m = pdata.LUT[pdata.read_mask(r["mask"])]
        mid = m.shape[1] // 2
        img = cv2.imread(r["image"], cv2.IMREAD_COLOR)
        for sl, mm in ((slice(0, mid), m[:, :mid]), (slice(mid, m.shape[1]), m[:, mid:])):
            lookup[img[:, sl].tobytes()] = mm
    man_rows, ev_rows = pe.run_dataset(man, splits, lambda patch: lookup[patch.tobytes()])
    assert len(man_rows) == 2 * len(man["kept"]) and len(ev_rows) == len(splits["val"])
    s = pe.summarize(man_rows, ev_rows)
    assert s["eval"]["pred_known_scale_minus_manual"]["mae"] < 0.3 and s["manual_all"]["measured_fraction"] > 0.9


def test_local_runner_on_synthetic_dataset(tmp_path):
    import json as _json
    from training import periorbital_data as pdata
    from training.ptosis_eval_local import evaluate_dir
    d = tmp_path / "combined_final_data"
    (d / pdata.IMG_SUB).mkdir(parents=True)
    (d / pdata.MASK_SUB).mkdir(parents=True)
    rng = np.random.default_rng(1)
    inv = {1: 2, 2: 3, 3: 5, 0: 0}
    groups = {}
    for i in range(60):
        lab = np.hstack([_eye(cover_px=int(rng.integers(5, 30))), _eye(cover_px=int(rng.integers(5, 30)))])
        stem = f"{i}_cfd" if i % 2 else f"{i}_celeb_crop_celeb"
        cv2.imwrite(str(d / pdata.IMG_SUB / f"{stem}.jpg"), np.clip(rng.integers(60, 200, (220, 440, 3)) + i, 0, 255).astype(np.uint8))
        cv2.imwrite(str(d / pdata.MASK_SUB / f"{stem}.png"), np.vectorize(inv.get)(lab).astype(np.uint8))
        groups[stem] = f"p{i}"
    import pathlib
    import os
    cands = [pathlib.Path(os.environ["PTOSIS_MODEL"])] if os.environ.get("PTOSIS_MODEL") else []
    cands += [pathlib.Path("dist/model_best_1.onnx"), pathlib.Path("../model_best_1.onnx")]
    model = next((c for c in cands if c.exists()), cands[-1])
    if not model.exists():
        import pytest
        pytest.skip("model not available")
    res = evaluate_dir(d, model, tmp_path / "out", expected_pairs=None, groups=groups)
    assert (tmp_path / "out" / "ptosis_eval_results.json").exists() and (tmp_path / "out" / "ptosis_eval_eyes.csv").exists()
    assert _json.loads((tmp_path / "out" / "ptosis_eval_results.json").read_text())["meta"]["eval_split"] == "val" and res["manual_all"]["n_eyes"] == 120


def test_refusal_diagnostic_separates_missing_sclera_from_normal_eye():
    from training import ptosis_refusal_diagnostic as dg
    normal = _eye(cover_px=10)
    no_sclera = normal.copy()
    no_sclera[no_sclera == 1] = 3                                           # الصلبة غير معلَّمة (تُعدّ جفناً/جلداً)
    a, b = dg.diagnose_eye(normal), dg.diagnose_eye(no_sclera)
    assert a["failure"] == "" and a["adj_sclera"] > 0.3 and a["n_limbus_pts"] >= 30
    assert b["failure"] != "" and b["sclera_to_iris"] == 0 and b["adj_sclera"] == 0.0
    rows = [{"stem": "x_cfd", "side": "L", "source": "CFD", **a}, {"stem": "y", "side": "L", "source": "CelebAMask-HQ", **b}]
    s = dg.summarize(rows)
    assert s["CFD"]["limbus_fail_fraction"] == 0.0 and s["CelebAMask-HQ"]["limbus_fail_fraction"] == 1.0


def test_small_iris_resolution_is_now_measurable_and_large_iris_params_are_unchanged():
    from core.geometry.limbus_mask import _resolution_params
    assert _resolution_params(250) == (3, 30) and _resolution_params(150) == (3, 30)          # CFD وصور الهاتف: القيم القديمة تماماً
    assert _resolution_params(120) == (2, 20) and _resolution_params(90)[0] == 1
    for r, cover in ((10, 5), (10, 3), (14, 6)):
        size = 6 * r
        lab = _eye(cover_px=cover, r_iris=r, size=size, cx=size // 2, cy=size // 2)
        m = pe.manual_eye(lab)
        assert m["ok"], (r, cover, m)
        expected_px = (size // 2) - ((size // 2) - r + cover) + 0.5
        assert abs(m["mrd1_mm"] * m["ppm"] - expected_px) < 1.0                                # أقل من بكسل واحد خطأ عند قزحية 20 بكسل


def test_local_runner_entrypoint_does_not_crash_before_terms_message():
    import subprocess
    import sys
    for args in (["--model", "x.onnx"], ["--diagnose"]):          # الخطأ السابق: NameError لأن نقطة الدخول سبقت تعريف diagnose_main
        r = subprocess.run([sys.executable, "-m", "training.ptosis_eval_local", *args], capture_output=True, text=True)
        assert "NameError" not in r.stderr and "accept-terms" in (r.stderr + r.stdout)
