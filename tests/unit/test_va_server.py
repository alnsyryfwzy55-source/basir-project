import json
import threading
import urllib.request
from pathlib import Path

import numpy as np

from core.visual_acuity.adaptive import p_correct
from tools.va_server import make_server


def _call(base, path, body=None):
    req = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return r.read()


def test_va_server_full_session_with_simulated_observer(tmp_path: Path):
    srv = make_server(0, tmp_path, seed=7, oracle=True)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        assert b"/api/start" in _call(base, "/")
        r = json.loads(_call(base, "/api/start", {"distance_mm": 4000, "px_per_mm": 3.6, "screen_w_px": 1920, "screen_h_px": 1080}))
        assert r["ok"]
        rng = np.random.default_rng(0)
        true = {"OD": 0.0, "OS": 0.5}
        for _ in range(200):
            t = json.loads(_call(base, "/api/trial"))
            if t["state"] == "switch":
                _call(base, "/api/ready", {})
                continue
            if t["state"] == "finished":
                break
            png = _call(base, "/trial.png?i=0")
            assert png[:4] == b"\x89PNG"
            size = None
            ok = rng.random() < 0.9                           # مشاهد جيد قرب الحد؛ المهم سلامة الدورة لا الدقة
            _call(base, "/api/answer", {"dir": t["orientation"] if ok else "none", "rt_ms": 800})
        res = json.loads(_call(base, "/api/trial"))
        assert res["state"] == "finished"
        r = res["result"]
        assert r["disclaimer"].startswith("research") and set(r["results"]) == {"OD", "OS"}
        assert len(list(tmp_path.glob("va_*.json"))) == 1
    finally:
        srv.shutdown()


def test_va_server_rejects_implausible_setup(tmp_path: Path):
    srv = make_server(0, tmp_path, oracle=True)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for body in ({"distance_mm": 400, "px_per_mm": 3.6}, {"distance_mm": 4000, "px_per_mm": 0.2}, {"distance_mm": 1000, "px_per_mm": 2.0, "screen_w_px": 1920, "screen_h_px": 1080}):
            try:
                _call(base, "/api/start", body)
                raise AssertionError("should have been rejected")
            except urllib.error.HTTPError as e:
                assert e.code == 400
    finally:
        srv.shutdown()
