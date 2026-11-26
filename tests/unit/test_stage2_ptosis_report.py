import json

from core.decision.ptosis_rules import decide_ptosis
from core.modules.ptosis import measure_lids
from core.report.ptosis_report import DISCLAIMER, render_html, result_json, write_report
from synthetic.eye_model import EyeModel, Lids, geometry, render_labels

M = EyeModel()


def _dec(a, b):
    ms = [measure_lids(render_labels(M, 0, 0, lids=Lids(cover_upper=c, cover_lower=0.08)), geometry(M, 0, 0)[1], M.px_per_mm) for c in (a, b)]
    return decide_ptosis(ms[0], ms[1], M.px_per_mm)


def test_fr18_result_json_follows_the_contract_and_carries_versions():
    r = result_json(_dec(0.12, 0.31), "ab" * 32, code_sha="deadbeef")
    for k in ("module", "value", "unit", "ci95", "n_frames_used", "decision", "reasons", "versions"):
        assert k in r
    assert r["module"] == "ptosis" and r["unit"] == "mm" and r["decision"] == "refer"
    assert r["versions"] == {"code": "deadbeef", "model": "ab" * 32, "decision": "decision_v1", "decision_status": "DRAFT_NOT_FROZEN", "protocol": "protocol_v1"}
    assert r["ci95"][0] < r["value"] < r["ci95"][1] and r["value"] == min(r["mrd1_mm"].values())


def test_fr18_html_shows_values_reasons_disclaimer_and_is_deterministic(tmp_path):
    r = result_json(_dec(0.12, 0.14), None, code_sha="x")
    h = render_html(r)
    assert DISCLAIMER in h and "MRD1" in h and "أسباب القرار" in h
    assert all(reason.split(" ")[0] in h for reason in r["reasons"])
    assert h == render_html(r)
    for k, v in r["mrd1_mm"].items():
        assert f"{v:.2f}" in h
    assert "decision_v1" in h and "DRAFT_NOT_FROZEN" in h


def test_fr18_write_report_creates_both_files_and_embeds_the_frame(tmp_path):
    img = tmp_path / "o.jpg"; img.write_bytes(b"\xff\xd8\xff\xd9")
    r = write_report(_dec(0.12, 0.31), tmp_path / "out", img, "cd" * 32, "x")
    assert json.loads((tmp_path / "out" / "result_ptosis.json").read_text(encoding="utf-8"))["decision"] == r["decision"]
    assert "data:image/jpeg;base64," in (tmp_path / "out" / "report_ptosis.html").read_text(encoding="utf-8")


def test_fr18_missing_eyes_still_gives_a_valid_report():
    r = result_json(decide_ptosis(None, None, M.px_per_mm), None, code_sha="x")
    assert r["decision"] == "inconclusive" and r["value"] is None and r["ci95"] is None
    assert "غير حاسم" in render_html(r)
