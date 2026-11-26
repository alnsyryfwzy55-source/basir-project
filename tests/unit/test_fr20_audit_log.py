import json

import pytest

from core.io.audit_log import AuditError, append, verify


def _log(tmp_path, n=5):
    p = tmp_path / "audit.jsonl"
    for i in range(n):
        append(p, f"2026-11-18T10:00:0{i}Z", "capture_app", "step", {"i": i})
    return p


def test_fr20_chain_verifies(tmp_path):
    p = _log(tmp_path)
    assert verify(p)["seq"] == 4


def test_fr20_modified_entry_detected(tmp_path):
    p = _log(tmp_path)
    lines = p.read_text().splitlines()
    rec = json.loads(lines[2]); rec["detail"]["i"] = 99
    lines[2] = json.dumps(rec, sort_keys=True, separators=(",", ":"))
    p.write_text("\n".join(lines) + "\n")
    with pytest.raises(AuditError):
        verify(p)


def test_fr20_deleted_or_reordered_entry_detected(tmp_path):
    p = _log(tmp_path)
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines[:1] + lines[2:]) + "\n")
    with pytest.raises(AuditError):
        verify(p)
    p.write_text("\n".join([lines[0], lines[2], lines[1]] + lines[3:]) + "\n")
    with pytest.raises(AuditError):
        verify(p)


def test_fr20_truncation_of_tail_is_not_detectable_by_chain_alone(tmp_path):
    # حد معروف: الحذف من الذيل لا يكسر السلسلة. يوثَّق هنا حتى لا يُعتمد عليه خطأً.
    p = _log(tmp_path)
    lines = p.read_text().splitlines()
    p.write_text("\n".join(lines[:3]) + "\n")
    assert verify(p)["seq"] == 2


def test_fr20_append_refuses_broken_log(tmp_path):
    p = _log(tmp_path)
    p.write_text(p.read_text().replace("capture_app", "attacker", 1))
    with pytest.raises(AuditError):
        append(p, "2026-11-18T11:00:00Z", "x", "y")
