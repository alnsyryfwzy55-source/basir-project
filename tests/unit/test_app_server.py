import json
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from core.report.plain_text import photo_summary, video_summary
from tools.app.server import make_app


def _req(base, path, body=None, headers=None):
    r = urllib.request.Request(base + path, data=body, headers=headers or {})
    with urllib.request.urlopen(r) as x:
        return x.read(), x.headers.get("Content-Type")


def _fake_runner(jobs, jid, opts):
    d = jobs.dir(jid)
    (d / "overlay.jpg").write_bytes(b"\xff\xd8fake")
    return {"overall": {"level": "ok", "title": "t", "message": "m"}, "items": [], "notes": [], "files": {"overlay": "overlay.jpg"}}


def _boom(jobs, jid, opts):
    raise ValueError("opencv cannot decode x")


def _serve(tmp_path, runner):
    srv, jobs = make_app(tmp_path, Path("w.onnx"), runner=runner, port=0, host="127.0.0.1")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def _wait(base, jid, n=100):
    for _ in range(n):
        j = json.loads(_req(base, f"/api/job/{jid}")[0])
        if j["status"] in ("done", "error"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_app_upload_job_result_file_and_delete(tmp_path):
    srv, base = _serve(tmp_path, _fake_runner)
    try:
        assert "فحص العيون".encode() in _req(base, "/")[0]
        jid = json.loads(_req(base, "/api/upload?kind=photo", b"\xff\xd8abc", {"X-Filename": "a.jpg", "Content-Type": "application/octet-stream"})[0])["id"]
        j = _wait(base, jid)
        assert j["status"] == "done" and j["overall"]["level"] == "ok"
        assert _req(base, f"/files/{jid}/overlay.jpg")[0].startswith(b"\xff\xd8")
        assert any(x["id"] == jid for x in json.loads(_req(base, "/api/recent")[0]))
        _req(base, f"/api/delete/{jid}", b"{}", {"Content-Type": "application/json"})
        assert not (tmp_path / jid).exists()
    finally:
        srv.shutdown()


def test_app_error_is_friendly_and_input_validated(tmp_path):
    srv, base = _serve(tmp_path, _boom)
    try:
        jid = json.loads(_req(base, "/api/upload?kind=video", b"xyz", {"X-Filename": "a.mp4"})[0])["id"]
        j = _wait(base, jid)
        assert j["status"] == "error" and "الفيديو" in j["error"] and "opencv" not in j["error"].lower()
        for path in ("/api/upload?kind=exe", "/api/upload?kind=photo"):
            try:
                _req(base, path, b"" if "photo" in path else b"x")
                raise AssertionError("must reject")
            except urllib.error.HTTPError as e:
                assert e.code == 400
        for bad in ("/files/../../etc/passwd", "/files/abcdefabcdef/secret.txt", "/api/job/zzzz"):
            try:
                _req(base, bad)
                raise AssertionError("must 404")
            except urllib.error.HTTPError as e:
                assert e.code == 404
    finally:
        srv.shutdown()


def test_app_serves_visual_acuity_page_and_api(tmp_path):
    srv, base = _serve(tmp_path, _fake_runner)
    try:
        assert b"/api/start" in _req(base, "/va")[0]
        r = json.loads(_req(base, "/api/start", json.dumps({"distance_mm": 4000, "px_per_mm": 3.6, "screen_w_px": 1920, "screen_h_px": 1080}).encode(), {"Content-Type": "application/json"})[0])
        assert r["ok"]
    finally:
        srv.shutdown()


def test_plain_text_never_gives_plain_normal_for_photo_and_flags_quality():
    base = {"ptosis_decision": {"decision": "normal", "mrd1_mm": {"OD": 5.0, "OS": 4.9}, "reasons": []},
            "tropia_experimental": {"decision": "normal", "value": 2.0, "direction": "exo", "reasons": []},
            "eyes": {"image_left_eye": {"ok": True, "px_per_mm_used": 15.0}, "image_right_eye": {"ok": False, "reason": "glint: not over the iris"}}}
    s = photo_summary(base)
    assert s["overall"]["level"] == "ok" and "الحول لا يُستبعد" in s["overall"]["message"]
    assert [i for i in s["items"] if i["key"] == "tropia"][0]["level"] == "unsure"            # الحول من صورة لا يُطمئن
    assert any("انعكاس" in n for n in s["notes"]) and any("بعيدة" in n for n in s["notes"])
    base["tropia_experimental"] = {"decision": "refer", "value": 14.0, "direction": "exo", "reasons": []}
    assert photo_summary(base)["overall"]["level"] == "refer"
    base["tropia_experimental"] = {"decision": "inconclusive", "reasons": ["horizontal deviation is symmetric between the eyes"]}
    s = photo_summary(base)
    assert s["overall"]["level"] == "unsure" and "العدسة" in s["items"][1]["message"]
    assert photo_summary({"eyes": {}})["overall"]["level"] == "unsure"


def test_plain_text_video_session_levels():
    res = {"modules": {"ptosis": {"decision": "normal", "reasons": []}, "tropia": {"decision": "normal", "reasons": []}, "cover": {"skipped": "x"}},
           "session_decision": {"decision": "inconclusive"}}
    s = video_summary(res)
    assert s["overall"]["level"] == "unsure" and "التغطية" in s["overall"]["message"]
    res["session_decision"] = {"decision": "normal"}
    res["modules"]["cover"] = {"decision": "normal", "reasons": []}
    assert video_summary(res)["overall"]["level"] == "ok"
