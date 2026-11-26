"""إعداد محطة الفحص مرة واحدة (يفعلها المشرف أو الفني، لا المستخدم): مقياس الشاشة والمسافة المعلَّمة على الأرض. بعدها لا يُسأل المستخدم عن بطاقة أو شريط.

    python -m tools.set_station --distance-cm 400 --card-px 340      # عرض بطاقة بنكية 85.6 ملم كما يظهر في صفحة المعايرة (بكسل جهاز)
    python -m tools.set_station --distance-cm 400 --px-per-mm 3.6    # أو المقياس مباشرة
يُكتب app_data/station.json. احذفه للعودة إلى الإعداد اليدوي.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from core.visual_acuity.geometry import CARD_WIDTH_MM, measurable_range

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--distance-cm", type=float, required=True)
    ap.add_argument("--px-per-mm", type=float)
    ap.add_argument("--card-px", type=float)
    ap.add_argument("--out", default="app_data/station.json")
    a = ap.parse_args()
    ppm = a.px_per_mm or (a.card_px / CARD_WIDTH_MM if a.card_px else None)
    if not ppm:
        raise SystemExit("حدد --px-per-mm أو --card-px")
    lo, hi = measurable_range(a.distance_cm * 10, ppm)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps({"distance_mm": a.distance_cm * 10, "px_per_mm": ppm}), encoding="utf-8")
    print(f"تم: المسافة {a.distance_cm:g} سم، المقياس {ppm:.3f} بكسل/ملم، المدى المقيس {lo} إلى {hi} logMAR")
