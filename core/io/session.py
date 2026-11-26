"""قراءة بيان الجلسة (session.json) والتحقق من مخططه (FR-03, FR-05)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

SCHEMA_VERSION = "1.0"
REQUIRED_KEYS = ("schema_version", "session_id", "protocol_version", "device", "locked", "steps")
REQUIRED_LOCKED = ("exposure_ns", "iso", "focus_diopters", "awb")


class SessionError(ValueError):
    pass


@dataclass(frozen=True)
class Session:
    session_id: str
    protocol_version: str
    device: dict
    locked: dict
    calibration_sticker_mm: float | None
    steps: list[dict]


def load_session(path: str | Path) -> Session:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    for k in REQUIRED_KEYS:
        if k not in data:
            raise SessionError(f"missing key: {k}")
    if data["schema_version"] != SCHEMA_VERSION:
        raise SessionError(f"unsupported schema_version: {data['schema_version']}")
    for k in REQUIRED_LOCKED:
        if k not in data["locked"]:
            raise SessionError(f"missing locked.{k}")
    for s in data["steps"]:
        if s["t_end_ms"] <= s["t_start_ms"]:
            raise SessionError(f"bad step interval: {s['name']}")
    return Session(
        session_id=data["session_id"],
        protocol_version=data["protocol_version"],
        device=data["device"],
        locked=data["locked"],
        calibration_sticker_mm=data.get("calibration_sticker_mm"),
        steps=data["steps"],
    )
