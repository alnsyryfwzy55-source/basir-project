import json

import pytest

from core.io.session import SessionError, load_session

GOOD = {
    "schema_version": "1.0",
    "session_id": "S-000001",
    "protocol_version": "protocol_v1",
    "device": {"model": "x", "resolution": [3840, 2160], "fps": 60},
    "locked": {"exposure_ns": 4000000, "iso": 200, "focus_diopters": 2.5, "awb": "locked"},
    "calibration_sticker_mm": 10.0,
    "steps": [{"name": "primary_gaze", "t_start_ms": 0, "t_end_ms": 10000}],
}


def _write(tmp_path, d):
    p = tmp_path / "session.json"
    p.write_text(json.dumps(d), encoding="utf-8")
    return p


def test_fr03_valid_session_loads(tmp_path):
    s = load_session(_write(tmp_path, GOOD))
    assert s.session_id == "S-000001" and s.calibration_sticker_mm == 10.0


@pytest.mark.parametrize("key", ["session_id", "device", "locked", "steps"])
def test_fr03_missing_key_rejected(tmp_path, key):
    d = {k: v for k, v in GOOD.items() if k != key}
    with pytest.raises(SessionError):
        load_session(_write(tmp_path, d))


def test_fr03_unlocked_camera_rejected(tmp_path):
    d = json.loads(json.dumps(GOOD))
    del d["locked"]["awb"]
    with pytest.raises(SessionError):
        load_session(_write(tmp_path, d))


def test_fr03_bad_step_interval_rejected(tmp_path):
    d = json.loads(json.dumps(GOOD))
    d["steps"][0]["t_end_ms"] = 0
    with pytest.raises(SessionError):
        load_session(_write(tmp_path, d))


def test_fr03_wrong_schema_version_rejected(tmp_path):
    d = dict(GOOD, schema_version="9.9")
    with pytest.raises(SessionError):
        load_session(_write(tmp_path, d))
