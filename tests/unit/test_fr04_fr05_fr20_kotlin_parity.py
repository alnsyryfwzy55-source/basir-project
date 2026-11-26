"""تطابق كود التطبيق (Kotlin، مُصرَّف ومُشغَّل بـ capture_app/tools/verify_pure_kotlin.sh) مع نواة بايثون.
العيّنات في capture_app/samples/ مولَّدة بالتشغيل الفعلي، وتُعاد بالسكربت نفسه عند أي تعديل في Kotlin."""
import json
from pathlib import Path

import numpy as np
import pytest

from core.io.audit_log import verify
from core.io.package import decrypt_file, unwrap_key
from core.quality.frame_quality import QualityConfig, assess_frame

S = Path(__file__).resolve().parents[2] / "capture_app" / "samples"


def _image():
    w, h = 64, 48
    img = np.empty((h, w), np.uint8)
    for r in range(h):
        for x in range(w):
            img[r, x] = (x * 37 + r * 91 + (x * r) % 17 * 5) % 200 + 20
    return img


def test_fr04_kotlin_live_quality_matches_python():
    k = json.loads((S / "kotlin_quality.json").read_text())
    q = assess_frame(_image(), QualityConfig())
    assert k["sharpness"] == pytest.approx(q.sharpness, rel=1e-9)
    assert k["mean_luma"] == pytest.approx(q.mean_luma, rel=1e-12)
    assert k["clipped_fraction"] == q.clipped_fraction and k["ok"] == q.ok


def test_fr04_protocol_thresholds_equal_python_defaults():
    import yaml
    cfg = yaml.safe_load((Path(__file__).resolve().parents[2] / "configs/protocol_v1.yaml").read_text(encoding="utf-8"))["quality"]
    d = QualityConfig()
    assert (cfg["min_sharpness"], cfg["max_clipped_fraction"], cfg["min_mean_luma"], cfg["max_mean_luma"]) == \
        (d.min_sharpness, d.max_clipped_fraction, d.min_mean_luma, d.max_mean_luma)


def test_fr20_python_verifies_kotlin_written_audit_chain():
    assert verify(S / "kotlin_audit.jsonl")["seq"] == 2


def test_fr20_kotlin_chain_tamper_detected(tmp_path):
    t = (S / "kotlin_audit.jsonl").read_text(encoding="utf-8").replace("lock_applied", "lock_applieD")
    p = tmp_path / "a.jsonl"; p.write_text(t, encoding="utf-8")
    with pytest.raises(Exception):
        verify(p)


def test_fr05_python_decrypts_kotlin_encrypted_package():
    d = S / "kotlin_package"
    meta = json.loads((d / "package.json").read_text(encoding="utf-8"))
    key = unwrap_key((S / "TEST_ONLY_rsa_private.pem").read_bytes(), (d / "key.wrap").read_bytes())
    assert key == bytes((i * 7 + 1) % 256 for i in range(32))
    plain = decrypt_file(key, meta["session_id"], meta["name"], (d / "video.bin.enc").read_bytes())
    assert plain.decode("utf-8") == meta["plain_utf8"]
