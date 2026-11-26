"""فحص جودة البيانات قبل التدريب: الأقنعة (أخطاء التسمية الصامتة) والصور (الضبابية والتعريض عبر فلتر النواة).

لا «تنظيف ضجيج» للصور: الضجيج الحقيقي (هاتف، ضغط HEVC، فلاش) جزء من النطاق الذي سيُقاس فيه النموذج، وإزالته من التدريب فقط
يخلق فجوة بين التدريب والتشغيل (قاعدة 12: معالجة واحدة للتدريب والتشغيل). المسموح: استبعاد الصور التالفة، وتشويش واقعي كتعزيز بيانات.
"""
from __future__ import annotations

import cv2
import numpy as np

from core.quality.frame_quality import QualityConfig, assess_frame

IRIS = 2  # معرّف فئة القزحية في CLASSES = [background, sclera, iris, lid]


def mask_issues(mask: np.ndarray, iris_id: int = IRIS, min_frac: float = 0.01, max_frac: float = 0.6) -> list[str]:
    """مشاكل تدل على قناع خاطئ أو ترميز خاطئ. القائمة الفارغة = لا مشكلة ظاهرة (لا يعني أن القناع دقيق)."""
    issues = []
    iris = (mask == iris_id).astype(np.uint8)
    frac = float(iris.mean())
    if frac == 0:
        return ["no_iris"]
    if frac < min_frac:
        issues.append("iris_too_small")
    if frac > max_frac:
        issues.append("iris_too_large")
    n, lab, st, _ = cv2.connectedComponentsWithStats(iris)
    areas = sorted((st[i, cv2.CC_STAT_AREA] for i in range(1, n)), reverse=True)
    if len(areas) > 1 and areas[1] > 0.05 * areas[0]:
        issues.append("iris_fragmented")                 # قزحية بمكوّنين كبيرين: غالباً ترميز خاطئ
    return issues


def image_issues(gray: np.ndarray, cfg: QualityConfig | None = None) -> list[str]:
    """يعيد استعمال فلتر الجودة في core (ضبابية، تعريض). عتبات الوضوح تتعلق بالدقة، فتُعاير لكل مصدر ولا تُطبَّق عمياء."""
    q = assess_frame(gray, cfg or QualityConfig())
    return list(q.reasons)
