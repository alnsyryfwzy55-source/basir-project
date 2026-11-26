"""ميل شديد لإحدى العينين نحو الزاوية (ADR-52): إشارة مرضية تُحال ولا تُرفض.

العين التي لا يُطابَق حوفها لقصر القوس المرئي (< 0.45) تُعدّ «غير موجودة» في فحص الجودة فتُرفض الصورة بـ «عين واحدة فقط». لكن إن كانت القزحية موجودة
(مساحة معقولة نسبةً إلى العين الأخرى) وبياض العين المرئي كله على جهة واحدة منها، فهذا ميل بالغ نحو الزاوية (حول واضح) أو تدلٍّ شديد، وهو ما نريد كشفه.
لا قيمة بدرجات المنشور هنا (الحوف لا يُقاس)؛ القرار «إحالة» بسبب مكتوب. العتبات في configs/severe_gaze_v1.yaml.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import yaml

from core.perception.postprocess import IRIS, SCLERA, keep_largest

_CFG = Path(__file__).resolve().parents[2] / "configs" / "severe_gaze_v1.yaml"


def load_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or _CFG).read_text(encoding="utf-8"))


def iris_edge_stats(labels: np.ndarray) -> dict:
    """مساحة أكبر مكوّن قزحية، ونسبة البياض المرئي على الجهة الأكثر امتلاءً من مركز القزحية (0.5 متوازن، 1 كله على جهة)."""
    iris = keep_largest(labels == IRIS)
    n = int(iris.sum())
    if n < 20:
        return {"iris_px": n, "side": None}
    cx = float(np.nonzero(iris)[1].mean())
    sx = np.nonzero(labels == SCLERA)[1]
    left, right = int((sx < cx).sum()), int((sx >= cx).sum())
    tot = left + right
    return {"iris_px": n, "side": (max(left, right) / tot) if tot else None, "sclera_px": tot}


def at_canthus(stats: dict, ref_iris_px: float, cfg: dict | None = None) -> bool:
    cfg = cfg or load_cfg()
    return bool(stats.get("side") is not None and ref_iris_px > 0 and stats["iris_px"] >= cfg["min_iris_area_ratio"] * ref_iris_px and stats["side"] >= cfg["min_side_fraction"])


def decide(hidden_eye: str, stats: dict, cfg: dict | None = None) -> dict:
    """hidden_eye: OD أو OS. قرار «إحالة» بصيغة وحدة الحول ليدخل التقرير نفسه."""
    cfg = cfg or load_cfg()
    return {"module": "tropia", "unit": "prism_diopter", "versions": {"decision": cfg["version"], "status": cfg["status"]}, "value": None, "direction": "severe_gaze_deviation",
            "decision": "refer", "hidden_iris_eye": hidden_eye,
            "reasons": [f"severe gaze deviation: the iris of {hidden_eye} sits at the eye corner (one-sided sclera {stats['side']:.2f} >= {cfg['min_side_fraction']}); no prism-diopter value"],
            "EXPERIMENTAL": "iris position only; fixation and anatomy not verified; not a diagnosis"}
