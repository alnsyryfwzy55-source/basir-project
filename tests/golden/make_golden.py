"""يولّد الملف الذهبي للمرحلة 0 (NFR-02). يُشغَّل يدوياً فقط عند تغيير مقصود، ويُراجَع الفرق قبل الالتزام."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests.unit.golden_inputs import compute  # noqa: E402

if __name__ == "__main__":
    out = Path(__file__).with_name("stage0_golden.json")
    out.write_text(json.dumps(compute(), indent=1, sort_keys=True), encoding="utf-8")
    print("wrote", out)
