import subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_fr01_app_protocol_asset_matches_yaml():
    r = subprocess.run([sys.executable, str(ROOT / "capture_app/tools/sync_protocol.py"), "--check"])
    assert r.returncode == 0, "run: python capture_app/tools/sync_protocol.py"
