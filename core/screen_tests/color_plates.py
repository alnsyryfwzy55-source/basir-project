"""لوحات رؤية الألوان الكاذبة (pseudoisochromatic) المولَّدة بالكود: رقم من نقاط ألوانها على «خط الالتباس» للأحمر والأخضر على خلفية من نقاط مختلفة.

لوحات أصلية (لا نسخ من لوحات إيشيهارا المحمية). تُختار ألوان كل لوحة بحثاً عشوائياً يتحقق آلياً بمحاكاة عمى الأحمر/الأخضر (core/screen_tests/cvd.py):
فرق لوني كبير للرؤية الطبيعية، وصغير جداً لمن يعاني عمى الأحمر أو الأخضر، وإضاءة متساوية (لا تُمكّن التخمين بالسطوع)، وتشويش إضاءة عشوائي لكل نقطة.
kind: control (يراها الجميع) | strong (فرق كبير: عمى كامل أو شديد) | subtle (فرق أصغر: يكشف الضعف الأخف).
"""
from __future__ import annotations

import colorsys

import cv2
import numpy as np

from core.screen_tests.cvd import chroma_delta, rgb_to_lab, simulate

NUMBERS = [12, 13, 15, 16, 18, 26, 27, 29, 35, 36, 37, 38, 42, 45, 46, 47, 49, 52, 53, 56, 57, 58, 62, 63, 65, 67, 68, 73, 74, 75, 76, 78, 82, 83, 85, 86, 87, 92, 93, 95, 96, 97, 98]
TARGET = {"strong": (70.0, 95.0, 11.0), "subtle": (36.0, 52.0, 6.0)}        # (أدنى فرق للطبيعي، أعلى فرق للطبيعي، أعلى فرق لمصاب بعمى كامل بالمحاكاة)


def _hls(h, s, l):
    r, g, b = colorsys.hls_to_rgb(h / 360.0, l, s)
    return np.array([r, g, b]) * 255.0


def choose_palette(kind: str, rng: np.random.Generator) -> dict:
    """يرجع {figure, bg (RGB 0..255), normal, cvd, dL} بعد التحقق بالمحاكاة. control لا يحتاج بحثاً."""
    if kind == "control":
        f, b = _hls(228, 0.55, 0.22), _hls(42, 0.55, 0.78)
        return {"figure": f, "bg": b, "normal": chroma_delta(f, b), "cvd": chroma_delta(simulate(f, "deutan"), simulate(b, "deutan")), "dL": abs(rgb_to_lab(f)[0] - rgb_to_lab(b)[0])}
    lo, hi, cap = TARGET[kind]
    best = None
    for _ in range(4000):
        l = rng.uniform(0.38, 0.62)
        f = _hls(rng.uniform(5, 50), rng.uniform(0.35, 0.95), l + rng.uniform(-0.02, 0.02))
        b = _hls(rng.uniform(62, 140), rng.uniform(0.25, 0.9), l + rng.uniform(-0.02, 0.02))
        n = chroma_delta(f, b)
        dL = abs(rgb_to_lab(f)[0] - rgb_to_lab(b)[0])
        if dL > 3.5 or not (lo <= n <= hi):
            continue
        d = max(chroma_delta(simulate(f, "deutan"), simulate(b, "deutan")), chroma_delta(simulate(f, "protan"), simulate(b, "protan")))
        if d <= cap and (best is None or d < best["cvd"]):
            best = {"figure": f, "bg": b, "normal": n, "cvd": d, "dL": dL}
    if best is None:                                                            # لا يحدث عملياً؛ نرفض بدل أن نعرض لوحة غير مضمونة
        raise RuntimeError(f"no valid palette for kind={kind}")
    return best


def _mask(number: str, size: int) -> np.ndarray:
    m = np.zeros((size, size), np.uint8)
    font, thick = cv2.FONT_HERSHEY_DUPLEX, max(8, int(size * 0.07))
    scale = 1.0
    for _ in range(40):
        (w, h), _b = cv2.getTextSize(number, font, scale, thick)
        if h >= size * 0.46:
            break
        scale *= 1.12
    (w, h), _b = cv2.getTextSize(number, font, scale, thick)
    cv2.putText(m, number, ((size - w) // 2, (size + h) // 2), font, scale, 255, thick, cv2.LINE_AA)
    return m


def _pack(size: int, rng: np.random.Generator) -> list[tuple[float, float, float]]:
    """تجميع دوائر غير متداخلة داخل قرص اللوحة (عشوائي بشبكة تسريع)."""
    R, c = size * 0.475, size / 2.0
    rmax, rmin, gap = size * 0.0165, size * 0.0072, size * 0.0025
    cell = 2 * rmax + gap
    grid: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
    dots: list[tuple[float, float, float]] = []
    for r in np.linspace(rmax, rmin, 9):
        for _ in range(5500):
            a, d = rng.uniform(0, 2 * np.pi), np.sqrt(rng.uniform(0, 1)) * (R - r)
            x, y = c + d * np.cos(a), c + d * np.sin(a)
            gx, gy = int(x // cell), int(y // cell)
            ok = True
            for ix in (gx - 1, gx, gx + 1):
                for iy in (gy - 1, gy, gy + 1):
                    for (ox, oy, orr) in grid.get((ix, iy), ()):
                        if (x - ox) ** 2 + (y - oy) ** 2 < (r + orr + gap) ** 2:
                            ok = False
                            break
                    if not ok:
                        break
                if not ok:
                    break
            if ok:
                grid.setdefault((gx, gy), []).append((x, y, r))
                dots.append((x, y, r))
    return dots


def make_plate(number: str, kind: str, seed: int, size: int = 720, return_dots: bool = False) -> tuple[np.ndarray, dict]:
    """يرجع (صورة BGR، بيانات: palette والرقم وجودة التحقق). حتمي بالبذرة."""
    rng = np.random.default_rng(seed)
    pal = choose_palette(kind, rng)
    mask = _mask(number, size)
    dots = _pack(size, rng)
    img = np.full((size, size, 3), (236, 238, 240), np.uint8)
    cv2.circle(img, (size // 2, size // 2), int(size * 0.485), (236, 238, 240), -1, cv2.LINE_AA)
    flags = []
    for (x, y, r) in dots:
        inside = mask[min(max(int(y), 0), size - 1), min(max(int(x), 0), size - 1)] > 0
        flags.append(bool(inside))
        base = pal["figure"] if inside else pal["bg"]
        lab = rgb_to_lab(base).copy()
        lab[0] = np.clip(lab[0] + rng.uniform(-11, 11), 8, 92)                    # تشويش إضاءة متماثل للشكل والخلفية
        rgb = _lab_to_rgb(lab)
        cv2.circle(img, (int(round(x)), int(round(y))), max(1, int(round(r))), (float(rgb[2]), float(rgb[1]), float(rgb[0])), -1, cv2.LINE_AA)
    meta = {"number": number, "kind": kind, "seed": seed, "n_dots": len(dots), "normal_delta": float(pal["normal"]), "cvd_delta": float(pal["cvd"]), "dL": float(pal["dL"]),
            "figure_rgb": [int(v) for v in pal["figure"]], "bg_rgb": [int(v) for v in pal["bg"]]}
    if return_dots:
        meta["dots"] = [(x, y, r, f) for (x, y, r), f in zip(dots, flags)]
    return img, meta


def _lab_to_rgb(lab: np.ndarray) -> np.ndarray:
    fy = (lab[0] + 16) / 116
    fx, fz = fy + lab[1] / 500, fy - lab[2] / 200
    inv = lambda t: t ** 3 if t ** 3 > 216 / 24389 else (116 * t - 16) / (24389 / 27)
    xyz = np.array([inv(fx) * 0.95047, inv(fy) * 1.0, inv(fz) * 1.08883])
    m = np.linalg.inv(np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]]))
    lin = m @ xyz
    c = np.clip(lin, 0, 1)
    return 255.0 * np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def plan_test(seed: int, n_strong: int = 3, n_subtle: int = 5) -> list[dict]:
    """خطة اختبار: لوحة تحكم أولاً ثم لوحات أحمر/أخضر بأرقام مختلفة (بالترتيب العشوائي بعد التحكم)."""
    rng = np.random.default_rng(seed)
    nums = [str(n) for n in rng.choice(NUMBERS, size=1 + n_strong + n_subtle, replace=False)]
    kinds = ["control"] + list(rng.permutation(["strong"] * n_strong + ["subtle"] * n_subtle))
    return [{"number": nums[i], "kind": kinds[i], "seed": int(rng.integers(1, 2**31 - 1))} for i in range(len(nums))]
