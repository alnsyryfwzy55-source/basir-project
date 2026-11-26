"""يولّد assets/protocol_v1.json من configs/protocol_v1.yaml (المصدر الوحيد للقيم).
    python capture_app/tools/sync_protocol.py          # يكتب الملف
    python capture_app/tools/sync_protocol.py --check  # يفشل إن اختلف
"""
import json, sys
from pathlib import Path
import yaml

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "configs" / "protocol_v1.yaml"
DST = ROOT / "capture_app" / "app" / "src" / "main" / "assets" / "protocol_v1.json"


def render() -> str:
    return json.dumps(yaml.safe_load(SRC.read_text(encoding="utf-8")), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if DST.exists() and DST.read_text(encoding="utf-8") == render() else 1)
    DST.write_text(render(), encoding="utf-8")
