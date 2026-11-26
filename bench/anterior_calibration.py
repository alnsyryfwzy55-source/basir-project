"""معايرة عتبات احمرار الملتحمة بمحاكاة (ADR-38): صور عيون سليمة حقيقية + تغيير توازن الأبيض + احمرار اصطناعي بأوعية.

**اصطناعي: لا ادعاء سريرياً.** يقيس نسبة (غير حاسم/إحالة/سليم) للعيون السليمة تحت انزياح توازن الأبيض، ومعدل الكشف عند شدات احمرار متدرجة.
    python -m bench.anterior_calibration [--weights dist/model_best_1.onnx] [--out reports/anterior_calibration.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

from core.decision.anterior_rules import decide_redness
from core.modules.anterior import load_cfg, redness_index
from core.perception.onnx_segmenter import load_segmenter
from core.perception.postprocess import SCLERA


def simulate_redness(patch: np.ndarray, labels: np.ndarray, s: float, rng) -> np.ndarray:
    """احمرار اصطناعي: امتصاص الأخضر والأزرق في الصلبة مع نسيج أوعية متفرع (s بين 0 و1)."""
    h, w = labels.shape
    noise = cv2.resize(rng.random((max(h // 24, 4), max(w // 24, 4))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)
    noise = cv2.GaussianBlur(noise, (0, 0), 3)
    v = np.clip((noise - noise.min()) / (np.ptp(noise) + 1e-6), 0, 1)
    v = np.clip((v - 0.35) / 0.65, 0, 1) ** 1.5
    k = (1.0 - s * (0.10 + 0.40 * v))
    out = patch.astype(np.float32)
    m = labels == SCLERA
    out[..., 1][m] *= k[m]
    out[..., 0][m] *= k[m]
    return np.clip(out, 0, 255).astype(np.uint8)


def wb(patch: np.ndarray, gains) -> np.ndarray:
    return np.clip(patch.astype(np.float32) * np.array([gains[2], gains[1], gains[0]], np.float32), 0, 255).astype(np.uint8)


def run(weights: Path, n: int = 120, seed: int = 0) -> dict:
    seg = load_segmenter(weights)
    cfg = load_cfg()
    rng = np.random.default_rng(seed)
    eyes = []
    for f in ("demo_11", "calib_2a"):
        img = cv2.imread(f"tools/app/demo/{f}.jpg")
        H, W = img.shape[:2]
        pair = []
        for x0, x1 in ((0, W // 2), (W // 2, W)):
            p = cv2.resize(img[:, x0:x1], None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            lab = seg.labels(p)
            from core.geometry.limbus_mask import fit_limbus_from_labels
            lim = fit_limbus_from_labels(lab)
            pair.append((p, lab, [lim.center[0], lim.center[1], lim.axes[0], lim.axes[1], lim.angle_deg]))
        eyes.append(pair)

    def decide(pair, sev_od, sev_os, w):
        res = []
        for (p, lab, lim), s in zip(pair, (sev_od, sev_os)):
            q = simulate_redness(p, lab, s, rng) if s > 0 else p
            g = rng.uniform(1 - w, 1 + w, 3) if w else np.ones(3)
            res.append(redness_index(wb(q, g), lab, lim, cfg))
        return decide_redness(res[0], res[1], cfg)["decision"]

    def rates(sev_od, sev_os, w):
        out = {"normal": 0, "inconclusive": 0, "refer": 0}
        for _ in range(n):
            for pair in eyes:
                gains_common = rng.uniform(1 - w, 1 + w, 3) if w else np.ones(3)
                res = []
                for (p, lab, lim), s in zip(pair, (sev_od, sev_os)):
                    q = simulate_redness(p, lab, s, rng) if s > 0 else p
                    res.append(redness_index(wb(q, gains_common), lab, lim, cfg))          # الإضاءة مشتركة بين العينين في الصورة نفسها
                out[decide_redness(res[0], res[1], cfg)["decision"]] += 1
        t = sum(out.values())
        return {k: round(v / t, 3) for k, v in out.items()}

    report = {"n_per_condition": n * 2, "thresholds": cfg["redness"], "healthy_white_balance": {}, "bilateral": {}, "unilateral": {}}
    base = [redness_index(p, lab, lim, cfg)["index"] for pair in eyes for (p, lab, lim) in pair]
    report["healthy_index_range"] = [round(min(base), 2), round(max(base), 2)]
    for w in (0.0, 0.03, 0.05, 0.08):
        report["healthy_white_balance"][f"±{int(w * 100)}%"] = rates(0, 0, w)
    for s in (0.15, 0.3, 0.5, 0.75, 1.0):
        report["bilateral"][f"s={s}"] = rates(s, s, 0.05)
        report["unilateral"][f"s={s}"] = rates(s, 0, 0.05)
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights", type=Path, default=Path("dist/model_best_1.onnx"))
    ap.add_argument("--out", type=Path, default=Path("reports/anterior_calibration.json"))
    ap.add_argument("--n", type=int, default=60)
    a = ap.parse_args()
    r = run(a.weights, a.n)
    a.out.write_text(json.dumps(r, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(r, indent=1, ensure_ascii=False))
