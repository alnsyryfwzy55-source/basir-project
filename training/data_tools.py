"""أدوات بيانات التدريب (المرحلة 1): بصمة SHA-256، كشف المكرر بالتجزئة الإدراكية، تقسيم حتمي حسب المجموعة (الشخص).

التقسيم حسب المجموعة (قاعدة 9): كل صور المجموعة الواحدة (شخص أو مصدر) في قسم واحد فقط. التجزئة الحتمية من SHA-256 لمعرّف
المجموعة مع بذرة، فلا تعتمد على ترتيب الملفات ولا على نسخة بايثون.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

SPLIT_FRACTIONS = (0.70, 0.15, 0.15)      # تدريب / تحقق / اختبار مقفل (docs/specification.md)


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def phash(gray: np.ndarray, hash_size: int = 8) -> int:
    """تجزئة إدراكية DCT (64 بت). صورتان متطابقتان تقريباً (قص/ضغط/تحجيم) تعطيان مسافة هامينغ صغيرة."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (hash_size * 4, hash_size * 4), interpolation=cv2.INTER_AREA).astype(np.float32)
    dct = cv2.dct(small)[:hash_size, :hash_size]
    med = np.median(dct[1:].ravel() if dct.size > 1 else dct.ravel())
    bits = (dct > med).ravel()
    return int("".join("1" if b else "0" for b in bits), 2)


def hamming(a: int, b: int) -> int:
    return (a ^ b).bit_count()


def find_duplicates(hashes: dict[str, int], max_hamming: int = 4) -> list[tuple[str, str, int]]:
    """أزواج (مفتاح، مفتاح، مسافة) المتقاربة. O(n²) كافية لعشرات الآلاف على Colab؛ للأكبر يلزم فهرس."""
    keys = sorted(hashes)
    out = []
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            d = hamming(hashes[a], hashes[b])
            if d <= max_hamming:
                out.append((a, b, d))
    return out


def group_split(group_of: dict[str, str], seed: int = 1234, fractions: tuple[float, float, float] = SPLIT_FRACTIONS) -> dict:
    """group_of: {معرّف الملف: معرّف المجموعة}. يرجع {'train': [...], 'val': [...], 'test': [...], 'sha256': ...}."""
    if abs(sum(fractions) - 1.0) > 1e-9:
        raise ValueError("fractions must sum to 1")
    groups = sorted(set(group_of.values()))
    if len(groups) < 10:
        raise ValueError(f"only {len(groups)} groups: too few for a person-level split")
    bucket = {}
    for g in groups:
        u = int(hashlib.sha256(f"{seed}:{g}".encode()).hexdigest()[:12], 16) / 16 ** 12
        bucket[g] = "train" if u < fractions[0] else ("val" if u < fractions[0] + fractions[1] else "test")
    splits = {"train": [], "val": [], "test": []}
    for f in sorted(group_of):
        splits[bucket[group_of[f]]].append(f)
    meta = {"seed": seed, "fractions": list(fractions), "n_groups": len(groups), **splits}
    meta["sha256"] = hashlib.sha256(json.dumps(splits, sort_keys=True).encode()).hexdigest()
    return meta


def assert_no_leakage(group_of: dict[str, str], splits: dict) -> None:
    where = {}
    for name in ("train", "val", "test"):
        for f in splits[name]:
            g = group_of[f]
            if where.setdefault(g, name) != name:
                raise AssertionError(f"group {g} appears in {where[g]} and {name}")
