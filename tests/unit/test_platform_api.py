"""منصة بصير (ADR-34): FR-04 (فحص كل صورة)، FR-05 (استيراد)، FR-17 (قرار بإجماع)، FR-19 (مراجعة الفاحص)، FR-20 (تدقيق)."""
import io
import json
import time
import urllib.error
import urllib.request
import threading
import zipfile
from pathlib import Path

import pytest

from core.io import audit_log
from core.quality import shot_quality as sq
from tools.app.platform_api import PlatformApi
from tools.app.server import make_app


def doc(level="normal"):
    return {"eyes": {"image_left_eye": {"ok": True, "px_per_mm_used": 21}, "image_right_eye": {"ok": True, "px_per_mm_used": 21}},
            "ptosis_decision": {"decision": level, "reasons": ["r"], "mrd1_mm": {"OD": 4.0, "OS": 4.0}, "versions": {}}}


@pytest.fixture
def api(tmp_path, monkeypatch):
    queue = {"verdicts": [], "docs": []}

    def fake_check(img, seg, cfg=None, require_glint=None):
        return queue["verdicts"].pop(0) if queue["verdicts"] else sq.ShotVerdict(True, "A", [], {"px_per_mm": 21.0, "sharpness": 50.0, "size": [4000, 3000]})

    monkeypatch.setattr(sq, "check_shot", fake_check)
    a = PlatformApi(tmp_path, tmp_path / "w.onnx", segmenter=object(), analyzer=lambda photo, out: queue["docs"].pop(0) if queue["docs"] else doc())
    a.q = queue
    return a


def call(a, method, path, body=None, headers=None):
    raw = json.dumps(body).encode() if isinstance(body, (dict, list)) else (body or b"")
    code, data, ctype, extra = a.handle(method, path, headers or {}, raw)
    return code, (json.loads(data) if ctype == "application/json" else data)


def new_session(a):
    _, p = call(a, "POST", "/api/p/patients", {"age_band": "18-29", "wears_correction": False, "consent": True})
    _, s = call(a, "POST", "/api/p/sessions", {"patient_id": p["id"]})
    return p, s


def shot(a, sid, source="camera"):
    return call(a, "POST", f"/api/p/sessions/{sid}/shot?step=primary_gaze&source={source}", b"\xff\xd8jpeg")


def wait_done(a, sid):
    for _ in range(100):
        _, s = call(a, "GET", f"/api/p/sessions/{sid}")
        if s["status"] in ("done", "error"):
            return s
        time.sleep(0.05)
    raise AssertionError("analysis did not finish")


def test_patient_requires_consent_and_valid_age_band(api):
    assert call(api, "POST", "/api/p/patients", {"age_band": "18-29"})[0] == 400
    assert call(api, "POST", "/api/p/patients", {"age_band": "999", "consent": True})[0] == 400
    code, p = call(api, "POST", "/api/p/patients", {"age_band": "6-10", "consent": True, "wears_correction": True})
    assert code == 201 and p["id"] == "P-0001" and "name" not in p


def test_fr04_rejected_shot_is_not_counted_and_reasons_returned(api):
    _, s = new_session(api)
    api.q["verdicts"].append(sq.ShotVerdict(False, None, ["blur", "no_glint"], {"sharpness": 3.0}))
    code, r = shot(api, s["id"])
    assert code == 200 and not r["accepted"] and r["reasons"] == ["blur", "no_glint"] and len(r["reasons_ar"]) == 2 and r["counts"]["eligible"] == 0
    assert shot(api, s["id"])[1]["counts"]["eligible"] == 1


def test_gallery_without_provenance_never_eligible_and_tier_b_is_eligible(api):
    """ADR-50: دقة B تدخل القرار (للفحوص التي تقبلها)؛ المعرض بلا إثبات أصل لا يدخل أبداً (ADR-48)."""
    _, s = new_session(api)
    assert shot(api, s["id"], "gallery")[1]["eligible"] is False
    api.q["verdicts"].append(sq.ShotVerdict(True, "B", [], {"px_per_mm": 12.0, "sharpness": 40.0}))
    assert shot(api, s["id"])[1]["eligible"] is True
    assert shot(api, s["id"], "camera_native")[1]["eligible"] is True

def test_bad_source_and_empty_body_rejected(api):
    _, s = new_session(api)
    assert call(api, "POST", f"/api/p/sessions/{s['id']}/shot?source=satellite", b"x")[0] == 400
    assert call(api, "POST", f"/api/p/sessions/{s['id']}/shot", b"")[0] == 400


def test_fr17_four_ok_shots_give_ok_and_two_give_unsure(api):
    _, s = new_session(api)
    for _ in range(4):
        shot(api, s["id"])
    assert call(api, "POST", f"/api/p/sessions/{s['id']}/finalize")[0] == 200
    done = wait_done(api, s["id"])
    assert done["status"] == "done" and done["result"]["overall"]["level"] == "ok" and done["result"]["n_valid"] == 4
    assert done["result"]["disclaimer"] and done["result"]["versions"]["quality"] == "platform_quality_v1"
    _, s2 = new_session(api)
    shot(api, s2["id"]); shot(api, s2["id"])
    call(api, "POST", f"/api/p/sessions/{s2['id']}/finalize")
    assert wait_done(api, s2["id"])["result"]["overall"]["level"] == "unsure"            # NFR-05: صور غير كافية ← غير حاسم، لا «سليم»


def test_fr17_one_refer_among_ok_is_unsure(api):
    _, s = new_session(api)
    for _ in range(4):
        shot(api, s["id"])
    api.q["docs"] += [doc("refer"), doc(), doc(), doc()]
    call(api, "POST", f"/api/p/sessions/{s['id']}/finalize")
    assert wait_done(api, s["id"])["result"]["overall"]["level"] == "unsure"


def test_closed_session_rejects_new_shots_and_double_finalize(api):
    _, s = new_session(api)
    for _ in range(3):
        shot(api, s["id"])
    call(api, "POST", f"/api/p/sessions/{s['id']}/finalize")
    wait_done(api, s["id"])
    assert shot(api, s["id"])[0] == 409
    assert call(api, "POST", f"/api/p/sessions/{s['id']}/finalize")[0] == 409


def test_fr19_review_only_after_done_and_decision_unchanged(api):
    _, s = new_session(api)
    for _ in range(3):
        shot(api, s["id"])
    assert call(api, "POST", f"/api/p/sessions/{s['id']}/review", {"verdict": "agree"})[0] == 409
    call(api, "POST", f"/api/p/sessions/{s['id']}/finalize")
    before = wait_done(api, s["id"])["result"]["overall"]
    assert call(api, "POST", f"/api/p/sessions/{s['id']}/review", {"verdict": "maybe"})[0] == 400
    code, rev = call(api, "POST", f"/api/p/sessions/{s['id']}/review", {"verdict": "disagree", "final": "refer", "note": "n", "examiner": "د"})
    after = call(api, "GET", f"/api/p/sessions/{s['id']}")[1]
    assert code == 200 and after["review"]["verdict"] == "disagree" and after["result"]["overall"] == before
    assert call(api, "GET", "/api/p/stats")[1]["reviews"] == {"agree": 0, "disagree": 1, "n": 1}


def test_fr20_audit_chain_intact_then_tamper_detected(api):
    _, s = new_session(api)
    shot(api, s["id"])
    a = call(api, "GET", f"/api/p/sessions/{s['id']}/audit")[1]
    assert a["intact"] and [e["event"] for e in a["entries"]][:2] == ["session_created", "shot_accepted"]
    f = api.store.session_dir(s["id"]) / "audit.jsonl"
    f.write_text(f.read_text(encoding="utf-8").replace("shot_accepted", "shot_acceptEd"), encoding="utf-8")
    assert call(api, "GET", f"/api/p/sessions/{s['id']}/audit")[1]["intact"] is False


def test_delete_session_removes_files_but_keeps_global_audit(api):
    p, s = new_session(api)
    shot(api, s["id"])
    call(api, "POST", f"/api/p/sessions/{s['id']}/delete")
    assert call(api, "GET", f"/api/p/sessions/{s['id']}")[0] == 404 and not api.store.session_dir(s["id"]).exists()
    events = [json.loads(x)["event"] for x in (api.store.root / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
    assert "session_deleted" in events


def make_zip(n=2, source="camera"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("session.json", json.dumps({"schema_version": "1.1", "device": {"model": "SM"}, "shots": [{"step": "primary_gaze", "file": f"shots/primary_gaze_{i}.jpg", "source": source, "tier": "A"} for i in range(n)]}))
        for i in range(n):
            z.writestr(f"shots/primary_gaze_{i}.jpg", b"\xff\xd8x")
    return b.getvalue()


def test_fr05_import_revalidates_every_shot_on_the_server(api):
    p, _ = new_session(api)
    api.q["verdicts"].append(sq.ShotVerdict(False, None, ["blur"], {}))                   # التطبيق قال A، المنصة تفحص بنفسها وترفض
    code, r = call(api, "POST", f"/api/p/import?patient_id={p['id']}", make_zip(2))
    assert code == 201 and [x["accepted"] for x in r["results"]] == [False, True]
    assert call(api, "POST", "/api/p/import?patient_id=P-9999", make_zip())[0] == 400
    assert call(api, "POST", f"/api/p/import?patient_id={p['id']}", b"junk")[0] == 400


def test_imported_gallery_package_is_not_eligible(api):
    p, _ = new_session(api)
    _, r = call(api, "POST", f"/api/p/import?patient_id={p['id']}", make_zip(2, "gallery"))
    assert [x["eligible"] for x in r["results"]] == [False, False]


def test_live_rejects_garbage_frame(api):
    assert call(api, "POST", "/api/p/live?full_width=4000", b"not-a-jpeg")[0] == 400


def serve(tmp_path, pin=None):
    srv, _ = make_app(tmp_path, tmp_path / "w.onnx", port=0, host="127.0.0.1", pin=pin, segmenter=object(), analyzer=lambda p, o: doc())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def http(base, path, data=None, headers=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=headers or {})) as r:
            return r.status, r.read(), r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.read(), e.headers


def test_pin_protects_all_api_but_not_the_login_page(tmp_path):
    srv, base = serve(tmp_path, pin="4321")
    try:
        assert http(base, "/")[0] == 200 and json.loads(http(base, "/api/p/state")[1])["auth_required"] is True
        assert http(base, "/api/p/patients")[0] == 401 and http(base, "/api/recent")[0] == 401
        assert http(base, "/api/p/login", b'{"pin":"0000"}')[0] == 401
        code, _, h = http(base, "/api/p/login", b'{"pin":"4321"}')
        cookie = h["Set-Cookie"].split(";")[0]
        assert code == 200 and "HttpOnly" in h["Set-Cookie"] and "SameSite=Strict" in h["Set-Cookie"]
        assert http(base, "/api/p/patients", headers={"Cookie": cookie})[0] == 200
    finally:
        srv.shutdown()


def test_static_serving_blocks_traversal_and_python_files(tmp_path):
    srv, base = serve(tmp_path)
    try:
        assert http(base, "/static/../server.py")[0] == 404
        assert http(base, "/static/%2e%2e/server.py")[0] == 404
        assert http(base, "/static/classic.html")[0] == 404         # امتداد غير مسموح
    finally:
        srv.shutdown()


def test_screen_tests_saved_per_patient_validated_and_listed(api):
    p, _ = new_session(api)
    good = {"patient_id": p["id"], "kind": "va", "summary": {"overall": {"level": "unsure", "title": "t", "message": "m"}, "items": []}, "detail": {"x": 1}}
    assert call(api, "POST", "/api/p/screen-tests", good)[0] == 201
    assert call(api, "POST", "/api/p/screen-tests", {**good, "kind": "other"})[0] == 400
    assert call(api, "POST", "/api/p/screen-tests", {**good, "patient_id": "P-9999"})[0] == 400
    assert call(api, "POST", "/api/p/screen-tests", {**good, "summary": {"overall": {"level": "great"}}})[0] == 400
    assert call(api, "POST", "/api/p/screen-tests", {**good, "detail": {"big": "x" * 70000}})[0] == 400
    rows = call(api, "GET", f"/api/p/screen-tests?patient_id={p['id']}")[1]
    assert len(rows) == 1 and rows[0]["kind"] == "va" and rows[0]["summary"]["overall"]["level"] == "unsure"
    assert call(api, "GET", "/api/p/screen-tests/status")[1]["farpoint_ready"] is False


def test_screen_size_diagonal_edid_remote_and_config(api, monkeypatch):
    import tools.app.platform_api as pa
    ss = pa.screen_size                                                          # الوحدة التي تستعملها المنصة فعلاً (مقاوم لإعادة تحميل الوحدات في اختبارات أخرى)
    r = call(api, "GET", "/api/p/screen-size?w=1920&h=1080&diag=15.6")[1]
    assert r["ok"] and r["source"] == "diagonal" and 5.4 < r["px_per_mm"] < 5.8
    assert call(api, "GET", "/api/p/screen-size?w=1920&h=1080&diag=2")[1]["ok"] is False
    assert call(api, "GET", "/api/p/screen-size?w=abc&h=1")[0] == 400
    # EDID فقط لطلب من الحاسوب نفسه
    monkeypatch.setattr(ss, "read_edids", lambda: [{"width_mm": 344.0, "height_mm": 194.0, "native_px": (1920, 1080), "source": "edid_mm"}])
    local = api.handle("GET", "/api/p/screen-size?w=1920&h=1080", {}, b"", "127.0.0.1")
    remote = api.handle("GET", "/api/p/screen-size?w=1920&h=1080", {}, b"", "192.168.1.9")
    assert json.loads(local[1])["ok"] and json.loads(local[1])["source"] == "edid_mm"
    assert json.loads(remote[1]) == {"ok": False, "reason": "remote_client"}
    cfg = call(api, "GET", "/api/p/screen-tests/config")[1]
    assert cfg["va"]["default_distance_mm"] == 1500 and cfg["status"] == "DRAFT"


def test_color_test_flow_keeps_answers_on_server_and_saves_result(api):
    p, _ = new_session(api)
    code, st = call(api, "POST", "/api/p/color/start", {"patient_id": p["id"]})
    assert code == 201 and st["n"] == 9
    tid = st["id"]
    for i in range(9):                                                              # كل لوحة صورة PNG حقيقية
        c, png = api.handle("GET", f"/api/p/color/{tid}/plate/{i}", {}, b"")[0:2]
        assert c == 200 and png[:4] == b"\x89PNG"
    plan = api._color[tid]["plan"]                                                  # الاختبار فقط يقرأ الخطة من ذاكرة الخادم
    for i, pl in enumerate(plan):
        assert call(api, "POST", f"/api/p/color/{tid}/answer", {"i": i, "answer": pl["number"]})[0] == 200
    code, res = call(api, "POST", f"/api/p/color/{tid}/finish")
    assert code == 200 and res["summary"]["overall"]["level"] == "ok" and res["correct"] == 8
    rows = call(api, "GET", f"/api/p/screen-tests?patient_id={p['id']}")[1]
    assert rows[0]["kind"] == "color" and rows[0]["summary"]["overall"]["level"] == "ok"
    assert call(api, "POST", f"/api/p/color/{tid}/finish")[1]["correct"] == 8       # إعادة الإنهاء لا تكرر الحفظ
    assert len(call(api, "GET", f"/api/p/screen-tests?patient_id={p['id']}")[1]) == 1


def test_color_test_rejects_bad_input_and_unknown_ids(api):
    assert call(api, "POST", "/api/p/color/start", {"patient_id": "P-9999"})[0] == 400
    _, st = call(api, "POST", "/api/p/color/start", {})
    tid = st["id"]
    assert call(api, "POST", f"/api/p/color/{tid}/answer", {"i": 99, "answer": "12"})[0] == 400
    assert call(api, "POST", f"/api/p/color/{tid}/answer", {"i": 0, "answer": "abc"})[0] == 400
    assert call(api, "GET", f"/api/p/color/{tid}/plate/99")[0] == 404
    assert call(api, "GET", "/api/p/color/0000000000000000/plate/0")[0] == 404
    assert json.loads(api.handle("POST", f"/api/p/color/{tid}/finish", {}, b"{}")[1])["summary"]["overall"]["level"] == "unsure"   # غير مكتمل


def test_amsler_evaluate_validates_and_decides(api):
    p, _ = new_session(api)
    clean = {"marks": [], "answers": {}}
    c, r = call(api, "POST", "/api/p/amsler/evaluate", {"n": 20, "patient_id": p["id"], "eyes": {"OD": clean, "OS": clean}})
    assert c == 200 and r["decision"] == "normal"
    c, r = call(api, "POST", "/api/p/amsler/evaluate", {"n": 20, "eyes": {"OD": {"marks": [[10, 9]], "answers": {"wavy": True}}, "OS": clean}})
    assert r["decision"] == "refer" and r["summary"]["overall"]["level"] == "refer"
    for bad in ({"n": 5, "eyes": {}}, {"n": 20, "eyes": {"OD": {"marks": [[99, 0]]}}}, {"n": 20, "eyes": {"OD": {"marks": "x"}}}):
        assert call(api, "POST", "/api/p/amsler/evaluate", bad)[0] == 400
    assert call(api, "GET", f"/api/p/screen-tests?patient_id={p['id']}")[1][0]["kind"] == "amsler"


def test_fr04_capture_guidance_config_is_served_with_acceptance_limits(api):
    """إرشاد التصوير الحي وقص العينين (ADR-40): العتبات من ملف إعداد مرقم، وحدود الإضاءة والدقة من إعداد القبول نفسه فلا تتعارض."""
    code, cfg = call(api, "GET", "/api/p/config")
    g = cfg["guide"]
    assert code == 200 and g["version"] == "capture_guidance_v1"
    assert g["luma_min"] == api.cfg["exposure"]["luma_min"] and g["luma_max"] == api.cfg["exposure"]["luma_max"]
    assert g["min_px_per_mm_a"] == api.cfg["resolution"]["min_px_per_mm_a"] == 20.0
    assert g["roll_max_deg"] == api.cfg["geometry"]["roll_max_deg"]
    assert 1.5 < g["crop"]["width_ipd"] < 4 and 0.6 < g["crop"]["height_ipd"] < 2.5


def test_fr18_session_items_carry_evidence_and_consistency(api):
    _, p = call(api, "POST", "/api/p/patients", {"age_band": "18-29", "wears_correction": False, "consent": True})
    _, s = call(api, "POST", "/api/p/sessions", {"patient_id": p["id"]})
    for _ in range(4):
        shot(api, s["id"], "camera")
    call(api, "POST", f"/api/p/sessions/{s['id']}/finalize", {})
    for _ in range(100):
        _, d = call(api, "GET", f"/api/p/sessions/{s['id']}")
        if d["status"] == "done":
            break
        time.sleep(0.1)
    it = next(i for i in d["result"]["items"] if i["key"] == "ptosis")
    assert it["evidence"]["level"] == "estimate" and it["evidence"]["consistency"]["level"] == "high"
    assert "evidence" in call(api, "GET", "/api/p/config")[1] and call(api, "GET", "/api/p/config")[1]["evidence"]["tropia"]["level"] == "indicative"
