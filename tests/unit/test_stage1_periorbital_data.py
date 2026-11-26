import cv2
import numpy as np
import pytest

from training.periorbital_data import (IMG_SUB, LUT, MASK_SUB, bilateral_patch, build_manifest, find_data_dir, make_splits,
                                       merge_groups)


def _fake(tmp, n=60, with_dupes=True):
    root = tmp / "x" / "combined_final_data"
    (root / IMG_SUB).mkdir(parents=True); (root / MASK_SUB).mkdir()
    groups, rng = {}, np.random.default_rng(0)
    for i in range(n):
        stem = f"{i}_celeb_crop_celeb"
        img = cv2.GaussianBlur(rng.integers(0, 255, (60, 120, 3), dtype=np.uint8), (0, 0), 2)
        m = np.zeros((60, 120), np.uint8)
        cv2.ellipse(m, (30, 30), (20, 14), 0, 0, 360, 5, -1)
        cv2.circle(m, (30, 30), 12, 3, -1)
        cv2.circle(m, (90, 30), 12, 3, -1)
        if i == 7:
            m[m == 3] = 2                       # بلا قزحية
        cv2.imwrite(str(root / IMG_SUB / f"{stem}.jpg"), img, [cv2.IMWRITE_JPEG_QUALITY, 98])
        cv2.imwrite(str(root / MASK_SUB / f"{stem}.png"), m)
        groups[stem] = f"celeb:{i // 2}"        # شخص لكل صورتين
    if with_dupes:                              # صورة 11 نسخة بايتية من 10
        (root / IMG_SUB / "11_celeb_crop_celeb.jpg").write_bytes((root / IMG_SUB / "10_celeb_crop_celeb.jpg").read_bytes())
    return root, groups


def test_manifest_excludes_no_iris_and_exact_duplicates(tmp_path):
    root, groups = _fake(tmp_path)
    assert find_data_dir(tmp_path) == root
    m = build_manifest(root, groups, expected_pairs=60)
    reasons = dict(m["excluded"])
    assert reasons["7_celeb_crop_celeb"] == "no_iris_label"
    assert reasons["11_celeb_crop_celeb"].startswith("exact_duplicate_of:10_")
    assert len(m["kept"]) == 58


def test_manifest_refuses_wrong_count_missing_group_and_bad_values(tmp_path):
    root, groups = _fake(tmp_path, with_dupes=False)
    with pytest.raises(ValueError):
        build_manifest(root, groups, expected_pairs=61)
    g2 = dict(groups); del g2["3_celeb_crop_celeb"]
    with pytest.raises(KeyError):
        build_manifest(root, g2, expected_pairs=60)
    bad = np.full((60, 120), 9, np.uint8)
    cv2.imwrite(str(root / MASK_SUB / "5_celeb_crop_celeb.png"), bad)
    with pytest.raises(ValueError):
        build_manifest(root, groups, expected_pairs=60)


def test_near_duplicates_are_merged_into_one_split_not_deleted(tmp_path):
    groups = {f"s{i}": f"p{i}" for i in range(40)}
    near = [("s1", "s2", 2), ("s2", "s3", 3), ("s10", "s20", 4)]
    merged = merge_groups(groups, near)
    assert merged["s1"] == merged["s2"] == merged["s3"] and merged["s10"] == merged["s20"] and merged["s5"] == "p5"
    manifest = {"kept": [{"stem": s, "group": g} for s, g in groups.items()], "near_pairs": near}
    sp = make_splits(manifest)
    pos = {sid.split("|")[0]: k for k in ("train", "val", "test") for sid in sp[k]}
    assert pos["s1"] == pos["s2"] == pos["s3"] and pos["s10"] == pos["s20"]
    assert len(sp["train"]) + len(sp["val"]) + len(sp["test"]) == 80          # لا فقد: كل الرقع محفوظة
    assert sp["n_groups_merged_by_phash"] == 3


def test_bilateral_patches_take_the_correct_halves_and_label_values_stay_exact():
    img = np.zeros((40, 80, 3), np.uint8); img[:, 40:] = 200
    m = np.zeros((40, 80), np.uint8); m[:, :40] = 3; m[:, 40:] = 5
    li, lm = bilateral_patch(img, m, "L", 32)
    ri, rm = bilateral_patch(img, m, "R", 32)
    assert li.mean() == 0 and ri.mean() == 200 and set(np.unique(lm)) == {3} and set(np.unique(rm)) == {5}
    assert li.shape == (32, 32, 3)


def test_label_lut_maps_brow_and_caruncle_to_ignore():
    assert [int(LUT[v]) for v in range(6)] == [0, 255, 1, 2, 255, 3]


def test_one_eye_with_fragmented_iris_excludes_the_parent_with_a_reason(tmp_path):
    root, groups = _fake(tmp_path, with_dupes=False)
    m = cv2.imread(str(root / MASK_SUB / "3_celeb_crop_celeb.png"), cv2.IMREAD_UNCHANGED)
    cv2.circle(m, (110, 8), 7, 3, -1)                     # قطعة قزحية ثانية كبيرة في العين اليمنى
    cv2.circle(m, (90, 52), 7, 3, -1)
    cv2.imwrite(str(root / MASK_SUB / "3_celeb_crop_celeb.png"), m)
    res = dict(build_manifest(root, groups, expected_pairs=60)["excluded"])
    assert res["3_celeb_crop_celeb"].startswith("mask_R:iris_fragmented")


def test_excluded_stems_need_no_group_but_kept_stems_do(tmp_path):
    root, groups = _fake(tmp_path)                        # 7: بلا قزحية، 11: نسخة بايتية من 10
    g = {k: v for k, v in groups.items() if k not in ("7_celeb_crop_celeb", "11_celeb_crop_celeb")}
    m = build_manifest(root, g, expected_pairs=60)         # لا يرفع: المستبعدان بلا مجموعة
    assert len(m["kept"]) == 58 and len(m["excluded"]) == 2
    del g["3_celeb_crop_celeb"]
    with pytest.raises(KeyError):
        build_manifest(root, g, expected_pairs=60)         # الصالح بلا مجموعة: خطأ صريح
