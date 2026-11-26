"""تحويل logMAR إلى صيغة سنلن 6 أمتار (6/x) لعرض مألوف: أقرب سطر قياسي، والقيمة العشرية."""
from __future__ import annotations

LINES = [("6/3", -0.30), ("6/4.5", -0.12), ("6/6", 0.0), ("6/7.5", 0.10), ("6/9", 0.18), ("6/12", 0.30), ("6/15", 0.40), ("6/18", 0.48), ("6/24", 0.60), ("6/30", 0.70),
         ("6/36", 0.78), ("6/60", 1.0), ("3/60", 1.3)]


def snellen6(logmar: float) -> str:
    return min(LINES, key=lambda x: abs(x[1] - logmar))[0]


def decimal_acuity(logmar: float) -> float:
    return round(10 ** (-logmar), 2)
