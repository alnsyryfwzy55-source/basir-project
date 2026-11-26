"""إعداد بيانات Periorbital Segmentation v1 للتدريب (المرحلة 1): قوائم، فحص جودة، تجميع الأشخاص، تقسيم آمن من التسرب، ورقع العينين.

بنية الأرشيف الرسمي (حسب سكربت التشغيل الأول المُدقَّق): `.../combined_final_data/combined_output_images/<stem>.jpg` و
`.../combined_output_masks/<stem>.png` (2842 زوجاً)، وstem مثل `10262_celeb_crop_celeb` أو `82_cfd`. الأقنعة: 0 خلفية، 1 حاجب، 2 صلبة،
3 قزحية+حدقة، 4 لحمية، 5 جفن. كل صورة ثنائية العينين: النصف الأيسر L والأيمن R عند المنتصف.

الأشخاص: `training/data/periorbital_groups.csv` (stem → معرّف الشخص) مستخرج من خريطة هويات CelebA وأسماء CFD في التشغيل الأول،
حتى لا يحتاج الدفتر تنزيل بيانات CelebA الوصفية. التكرار الإدراكي (pHash ≤ 4) لا يُحذف بل **تُدمج مجموعاته** فيقعان في القسم نفسه
(الحذف على صور مقصوصة موحّدة يزيل أشخاصاً مختلفين؛ الدمج يمنع التسرب دون فقد بيانات).
"""
from __future__ import annotations

import csv
import hashlib
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from training.data_tools import assert_no_leakage, find_duplicates, group_split, phash
from training.qc import mask_issues

IGNORE = 255
LUT = np.full(256, IGNORE, np.uint8)
LUT[0], LUT[2], LUT[3], LUT[5] = 0, 1, 2, 3          # خلفية، صلبة، قزحية+حدقة، جفن (1 و4 متجاهَلان)
CLASSES = ["background", "sclera", "iris", "lid"]
EXPECTED_PAIRS = 2842
IMG_SUB, MASK_SUB = "combined_output_images", "combined_output_masks"


def find_data_dir(root: str | Path) -> Path:
    hits = [p.parent for p in Path(root).rglob(IMG_SUB) if p.is_dir()]
    if len(hits) != 1:
        raise FileNotFoundError(f"expected exactly one '{IMG_SUB}' under {root}, found {len(hits)}")
    return hits[0]


def read_groups(path: str | Path) -> dict[str, str]:
    with open(path, newline="", encoding="utf-8") as f:
        return {r["stem"]: r["group"] for r in csv.DictReader(f)}


def read_mask(path: str | Path) -> np.ndarray:
    m = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if m is None:
        raise ValueError(f"unreadable mask {path}")
    return (m[..., 0] if m.ndim == 3 else m).astype(np.uint8)


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_manifest(data_dir: str | Path, groups: dict[str, str], expected_pairs: int | None = EXPECTED_PAIRS, max_hamming: int = 4) -> dict:
    d = Path(data_dir)
    masks = sorted((d / MASK_SUB).glob("*.png"))
    if expected_pairs is not None and len(masks) != expected_pairs:
        raise ValueError(f"expected {expected_pairs} masks, found {len(masks)}")
    kept, excluded, seen, phashes, raw = [], [], {}, {}, Counter()
    for mp in masks:
        stem = mp.stem
        ip = d / IMG_SUB / f"{stem}.jpg"
        if not ip.exists():
            raise FileNotFoundError(f"missing image for {mp.name}")
        img, msk = cv2.imread(str(ip), cv2.IMREAD_COLOR), read_mask(mp)
        if img is None:
            raise ValueError(f"unreadable image {stem}")
        if img.shape[:2] != msk.shape[:2]:
            raise ValueError(f"size mismatch {stem}: {img.shape[:2]} vs {msk.shape[:2]}")
        vals, cnt = np.unique(msk, return_counts=True)
        if set(vals.tolist()) - {0, 1, 2, 3, 4, 5}:
            raise ValueError(f"unexpected mask values in {stem}: {sorted(set(vals.tolist()) - {0, 1, 2, 3, 4, 5})}")
        raw.update(dict(zip(vals.tolist(), cnt.tolist())))
        mapped = LUT[msk]
        mid = mapped.shape[1] // 2
        issues = sorted({f"{side}:{i}" for side, half in (("L", mapped[:, :mid]), ("R", mapped[:, mid:]))
                         for i in mask_issues(half, iris_id=2, min_frac=0.005)})   # فحص كل عين على حدة (القناع الكامل فيه قزحيتان)
        if not (mapped == 2).any():
            excluded.append((stem, "no_iris_label")); continue
        if issues:
            excluded.append((stem, "mask_" + "+".join(issues))); continue
        h = _sha(ip)
        if h in seen:
            excluded.append((stem, f"exact_duplicate_of:{seen[h]}")); continue
        if stem not in groups:             # المجموعة لازمة للصالح فقط (المستبعدون: بلا قزحية أو نسخ مكررة، لا مجموعة لهم في الملف)
            raise KeyError(f"no person group for {stem}")
        seen[h] = stem
        phashes[stem] = phash(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
        kept.append({"stem": stem, "image": str(ip), "mask": str(mp), "group": groups[stem], "h": img.shape[0], "w": img.shape[1]})
    near = find_duplicates(phashes, max_hamming=max_hamming)
    return {"kept": kept, "excluded": excluded, "near_pairs": near, "raw_values": {int(k): int(v) for k, v in sorted(raw.items())}}


def merge_groups(group_of_stem: dict[str, str], near_pairs: list[tuple[str, str, int]]) -> dict[str, str]:
    """يدمج مجموعات الصور المتقاربة إدراكياً (union-find) فتصير مجموعة واحدة تُقسَّم كلها إلى قسم واحد."""
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for g in set(group_of_stem.values()):
        find(g)
    for a, b, _ in near_pairs:
        ra, rb = find(group_of_stem[a]), find(group_of_stem[b])
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)
    return {s: find(g) for s, g in group_of_stem.items()}


def make_splits(manifest: dict, seed: int = 1234) -> dict:
    stems = {r["stem"]: r["group"] for r in manifest["kept"]}
    merged = merge_groups(stems, manifest["near_pairs"])
    sample_group = {f"{s}|{side}": merged[s] for s in stems for side in ("L", "R")}
    splits = group_split(sample_group, seed=seed)
    assert_no_leakage(sample_group, splits)
    orig_group = {f"{s}|{side}": stems[s] for s in stems for side in ("L", "R")}
    assert_no_leakage(orig_group, splits)                                  # لا تسرب بالهوية الأصلية أيضاً
    pos = {}
    for name in ("train", "val", "test"):
        for sid in splits[name]:
            pos[sid.split("|")[0]] = name
    n_merged = len(set(stems.values())) - len(set(merged.values()))
    crossing = [(a, b) for a, b, _ in manifest["near_pairs"] if pos[a] != pos[b]]
    if crossing:
        raise AssertionError(f"{len(crossing)} near-duplicate pairs cross splits")
    splits["n_groups_after_merge"] = len(set(merged.values()))
    splits["n_groups_merged_by_phash"] = n_merged
    return splits


def bilateral_patch(image: np.ndarray, mask: np.ndarray | None, side: str, size: int):
    """يقسم عند المنتصف ويعيد (صورة size×size، قناع أو None). القناع بأقرب جار (لا استيفاء قيم الفئات)."""
    mid = image.shape[1] // 2
    sl = slice(0, mid) if side == "L" else slice(mid, image.shape[1])
    im = cv2.resize(image[:, sl], (size, size), interpolation=cv2.INTER_AREA)
    if mask is None:
        return im, None
    return im, cv2.resize(mask[:, sl], (size, size), interpolation=cv2.INTER_NEAREST)
