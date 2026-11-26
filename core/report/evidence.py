"""مستوى الدليل واتساق القياس لكل بند في نتيجة الجلسة (ADR-44). منطق خالص بلا اعتماد على المنصة.

اتساق القياس = تشتت القيمة نفسها عبر الصور الصالحة (تكرار الالتقاط داخل الجلسة). هو ليس دقة: قياس ثابت قد يكون منحازاً.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

CFG_PATH = Path(__file__).resolve().parents[2] / "configs" / "evidence_levels_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or CFG_PATH).read_text(encoding="utf-8"))


def _values(series: list[dict], key: str) -> list[float]:
    """قيم لكل عين مفصولة (dict) أو قيمة واحدة؛ تُرجع قائمة تشتت كل عين على حدة."""
    out: dict[str, list[float]] = {}
    for s in series:
        v = s.get(key)
        if isinstance(v, dict):
            for eye, x in v.items():
                if isinstance(x, (int, float)) and np.isfinite(x):
                    out.setdefault(eye, []).append(float(x))
        elif isinstance(v, (int, float)) and np.isfinite(v):
            out.setdefault("_", []).append(float(v))
    return out  # type: ignore[return-value]


def consistency(series: list[dict], spec: dict, min_shots: int) -> dict:
    per = _values(series, spec["key"])
    sds = [float(np.std(x, ddof=1)) for x in per.values() if len(x) >= min_shots]
    if not sds:
        return {"level": "na", "n": max((len(x) for x in per.values()), default=0)}
    sd = max(sds)                                                    # الأسوأ بين العينين: لا نخفي عين متقلبة
    lv = "high" if sd <= spec["high_sd"] else "medium" if sd <= spec["medium_sd"] else "low"
    return {"level": lv, "sd": round(sd, 2), "unit_ar": spec["unit_ar"], "n": max(len(x) for x in per.values())}


def annotate(items: list[dict], series: list[dict], cfg: dict | None = None) -> list[dict]:
    """يضيف لكل بند `evidence` = {level, label_ar, consistency}. لا يغيّر مستوى القرار ولا قيمته."""
    cfg = cfg or load_cfg()
    for it in items:
        m = cfg["modules"].get(it["key"])
        if not m:
            continue
        c = cfg["consistency"].get(it["key"])
        it["evidence"] = {"level": m["level"], "label_ar": cfg["levels"][m["level"]]["label_ar"],
                          "consistency": consistency(series, c, cfg["consistency"]["min_shots"]) if c else {"level": "na", "n": 0}}
    return items
