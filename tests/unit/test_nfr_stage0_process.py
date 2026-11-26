import csv
import json
import re
from pathlib import Path

import pytest

from tests.unit.golden_inputs import compute
from tools.check_traceability import check

ROOT = Path(__file__).resolve().parents[2]


def test_nfr02_golden_file_matches():
    golden = json.loads((ROOT / "tests/golden/stage0_golden.json").read_text(encoding="utf-8"))
    got = compute()
    assert got.keys() == golden.keys()
    for sect, vals in golden.items():
        assert got[sect].keys() == vals.keys()
        for k, v in vals.items():
            if isinstance(v, bool):
                assert got[sect][k] is v, (sect, k)
            else:
                assert got[sect][k] == pytest.approx(v, rel=1e-6, abs=1e-9), (sect, k)


def test_nfr02_same_input_same_output_twice():
    assert compute() == compute()


def test_nfr04_traceability_has_no_gaps():
    assert check() == []


def test_nfr04_checker_detects_a_missing_test(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/specification.md").write_text("| FR-99 | x | 0 |\n", encoding="utf-8")
    (tmp_path / "docs/traceability.csv").write_text("requirement,test,risk,stage\n", encoding="utf-8")
    assert any("FR-99" in e for e in check(tmp_path))


def test_nfr04_checker_detects_a_nonexistent_test_file(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/specification.md").write_text("| FR-99 | x | 0 |\n", encoding="utf-8")
    (tmp_path / "docs/traceability.csv").write_text("requirement,test,risk,stage\nFR-99,tests/nope.py,r,0\n", encoding="utf-8")
    assert any("missing" in e for e in check(tmp_path))


def test_nfr09_dependencies_are_pinned():
    lines = [l.strip() for l in (ROOT / "requirements.txt").read_text().splitlines() if l.strip() and not l.startswith("#")]
    assert lines and all(re.fullmatch(r"[A-Za-z0-9_.\-]+==[0-9][^\s]*", l) for l in lines)
    for name in ("numpy", "opencv-python-headless", "pyyaml", "scipy", "cryptography"):
        assert any(l.lower().startswith(name) for l in lines), name


def test_nfr06_privacy_policy_has_required_sections():
    t = (ROOT / "docs/privacy_policy.md").read_text(encoding="utf-8")
    for must in ("الموافقة", "الاحتفاظ", "الحذف", "الفصل", "التشفير"):
        assert must in t, must


def test_nfr12_risk_register_complete():
    rows = list(csv.DictReader((ROOT / "docs/risk_register.csv").open(encoding="utf-8")))
    assert len(rows) >= 10
    for r in rows:
        for col in ("id", "hazard", "harm", "severity", "probability", "control", "verification", "status"):
            assert r[col].strip(), (r["id"], col)
