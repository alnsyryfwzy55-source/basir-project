"""كثافة الدقة لكل فحص (ADR-50): صورة دقة B تدخل فحوص الجفن والاحمرار، ولا تدخل فحص الانحراف والحدقة (A فقط).

النواة وحدها تعرف هذه القاعدة (قاعدة 12)؛ المنصة تستدعيها بعد تحليل كل صورة وبعد الإجماع.
"""
from __future__ import annotations

from pathlib import Path

import yaml

_CFG = Path(__file__).resolve().parents[2] / "configs" / "exam_density_v1.yaml"
_RANK = {"A": 2, "B": 1}
NOT_MEASURED_MSG = "لم يُقَس في عدد كافٍ من الصور."          # نص الإجماع حين تقلّ الصور المقيسة عن الحد الأدنى
TITLES = {"tropia": "انحراف العينين", "anisocoria": "حجم الحدقتين", "ptosis": "الجفون", "lidheight": "ارتفاع الجفن العلوي", "redness": "احمرار الملتحمة"}


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))


def tier_ok(tier: str | None, need: str) -> bool:
    return _RANK.get(tier or "", 0) >= _RANK[need]


def filter_items(items: list[dict], tier: str | None, cfg: dict) -> list[dict]:
    """يحذف من صورة دقتها منخفضة البنود التي تحتاج دقة أعلى (لا تُحتسب «غير حاسم» بل «لم تُقَس هنا»)."""
    need = cfg["min_tier"]
    return [i for i in items if tier_ok(tier, need.get(i["key"], "B"))]


def shortfall_message(best_ppm: float, a_ppm: float) -> str:
    """رسالة تقول كم تقترب: الكثافة تتناسب عكسياً مع المسافة، فالمطلوب تقليلها بنسبة 1 - الحالية/المطلوبة."""
    pct = max(5, round((1 - best_ppm / a_ppm) * 100 / 5) * 5) if 0 < best_ppm < a_ppm else 5
    return f"دقة الصور {best_ppm:.1f} من {a_ppm:.0f} بكسل/ملم المطلوبة لهذا الفحص: قرّب الهاتف نحو {pct}% من المسافة الحالية ثم أعد التصوير."


def complete_items(items: list[dict], shots: list[tuple[str | None, float]], cfg: dict, a_ppm: float) -> list[dict]:
    """بعد الإجماع: أي فحص يحتاج A ولم تُقِسه ثلاث صور A (أو غاب) يُكتب «غير حاسم» بسبب الدقة وبالمسافة المطلوبة.

    shots: [(tier, px_per_mm)] لكل الصور الداخلة في القرار.
    """
    if not shots:
        return items
    best = max((p for t, p in shots if p), default=0.0)
    has_a = any(t == "A" for t, _ in shots)
    out, seen = [], set()
    for i in items:
        seen.add(i["key"])
        need = cfg["min_tier"].get(i["key"])
        if need == "A" and i["level"] == "unsure" and i.get("message") == NOT_MEASURED_MSG:
            i = {**i, "message": shortfall_message(best, a_ppm), "value": None, "capped": False,
                 "details": {**i.get("details", {}), "min_tier": "A", "best_px_per_mm": round(best, 2)}}
        out.append(i)
    for key, need in cfg["min_tier"].items():
        if need == "A" and key not in seen and key == "tropia" and not has_a:      # الغياب بسبب الدقة فقط؛ إن وُجدت صور A فالسبب آخر ولا نختلقه
            out.append({"key": key, "title": TITLES[key], "level": "unsure", "value": None, "message": shortfall_message(best, a_ppm), "capped": False,
                        "details": {"decision": "inconclusive", "reasons": ["resolution below exam minimum (exam_density_v1)"], "min_tier": "A", "best_px_per_mm": round(best, 2)}})
    return out
