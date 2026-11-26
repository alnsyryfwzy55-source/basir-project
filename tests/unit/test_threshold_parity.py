"""توحيد العتبات (ADR-48/§7.4): العتبات المشتركة بين تطبيق التصوير والمنصة والإرشاد الحي متطابقة، والاستثناءات مسمّاة."""
import json

import yaml

P = yaml.safe_load(open("configs/platform_quality_v1.yaml", encoding="utf-8"))
G = yaml.safe_load(open("configs/capture_guidance_v1.yaml", encoding="utf-8"))
A = json.load(open("capture_app/app/src/main/assets/quality_v1.json", encoding="utf-8"))["validator"]
# استثناءات مقصودة: مقياسا الحدة والحرق مختلفان (تطبيق: لابلاس خام؛ منصة: مطبَّع لقطر القزحية 64)، ولا يُقارنان.


def test_resolution_parity():
    for k in ("min_px_per_mm_a", "min_px_per_mm_b", "min_long_side_px"):
        assert A[k] == P["resolution"][k], k


def test_exposure_parity():
    assert A["luma_min"] == P["exposure"]["luma_min"] and A["luma_max"] == P["exposure"]["luma_max"]


def test_geometry_parity_with_guidance():
    assert A["roll_max_deg"] == P["geometry"]["roll_max_deg"] == G["roll_max_deg"]
    assert A["ear_min"] == G["ear_min"]
    assert A["yaw_max"] == G["yaw_max"]
