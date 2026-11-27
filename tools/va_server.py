"""خادم محلي لاختبار حدة البصر على شاشة الحاسوب (ADR-22). كل الحساب في core/visual_acuity وcore/decision؛ الصفحة تعرض وتلتقط المفاتيح فقط.

    python -m tools.va_server [--port 8765] [--out va_sessions] [--seed 1]
ثم افتح http://127.0.0.1:8765 . العين اليمنى أولاً ثم اليسرى. تُحفظ الجلسة JSON في مجلد --out.
"""
from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import cv2
import numpy as np

from core.decision.refractive_rules import decide_refractive, load_cfg as refractive_cfg
from core.decision.va_rules import decide_pair, load_cfg
from core.calibration.webcam_distance import calibrate_f, estimate as estimate_distance
from core.report.plain_text import farpoint_summary, va_summary
from core.visual_acuity.farpoint import classify, fit_far_point
from core.visual_acuity.adaptive import AdaptiveAcuity
from core.visual_acuity.geometry import measurable_range, stroke_px
from core.visual_acuity.render import ORIENTATIONS, landolt_c

ROOT = Path(__file__).resolve().parent
EYES = ("OD", "OS")
SWITCH_MSG = {"OS": "غطِّ العين اليمنى الآن (بالكف دون ضغط)", "OD_ph": "افتح العينين ثم غطِّ اليسرى، وضع ثقب الورقة أمام العين اليمنى", "OS_ph": "غطِّ اليمنى، وضع ثقب الورقة أمام العين اليسرى"}


class Session:
    def __init__(self, distance_mm, px_per_mm, screen_px, seed, oracle=False, pinhole=False, wears_correction=False):
        if not (250 <= distance_mm <= 8000):                                   # من 25 سم (حدة القريب بالذراع) إلى 8 م (البعيد)
            raise ValueError("distance must be between 0.25 m and 8 m")
        if not (1.0 <= px_per_mm <= 30.0):
            raise ValueError("calibration implausible: px/mm must be between 1 and 30 (check the card width)")
        self.distance_mm, self.px_per_mm, self.oracle = distance_mm, px_per_mm, oracle
        self.lo, self.hi = measurable_range(distance_mm, px_per_mm, screen_px)
        if self.hi - self.lo < 0.8:
            raise ValueError(f"measurable range {self.lo}..{self.hi} logMAR too narrow: increase the viewing distance or use a larger/higher-resolution screen")
        self.phases = list(EYES) + (["OD_ph", "OS_ph"] if pinhole else [])
        self.wears_correction = bool(wears_correction)
        self.est = {e: AdaptiveAcuity(self.lo, self.hi) for e in self.phases}
        self.rts = {e: [] for e in self.phases}
        self.rng = np.random.default_rng(seed)
        self.eye_i, self.pending, self.waiting, self.result, self.cfg = 0, None, False, None, load_cfg()
        self.started = time.time()

    @property
    def eye(self):
        return self.phases[self.eye_i]

    def trial(self) -> dict:
        if self.result is not None:
            return {"state": "finished", "result": self.result}
        if self.waiting:
            return {"state": "switch", "message": SWITCH_MSG.get(self.eye, "جاهز")}
        a = self.est[self.eye]
        size = a.next_size()
        orient = list(ORIENTATIONS)[int(self.rng.integers(4))]
        self.pending = (size, orient)
        out = {"state": "trial", "eye": self.eye, "index": len(a.history)}
        if self.oracle:
            out["orientation"] = orient
        return out

    def png(self) -> bytes:
        size, orient = self.pending
        img = landolt_c(stroke_px(size, self.distance_mm, self.px_per_mm), orient)
        return cv2.imencode(".png", img)[1].tobytes()

    def answer(self, d: str | None, rt_ms: float) -> None:
        size, orient = self.pending
        a = self.est[self.eye]
        a.update(size, d == orient)
        self.rts[self.eye].append(float(rt_ms))
        if a.done:
            if self.eye_i < len(self.phases) - 1:
                self.eye_i, self.waiting = self.eye_i + 1, True
            else:
                self.finish()

    def finish(self):
        res = {e: self.est[e].result() for e in self.phases}
        q = {e: {"fast_fraction": float(np.mean([r < self.cfg["fast_response_ms"] for r in self.rts[e]])) if self.rts[e] else 0.0, "distance_error": 0.0} for e in self.phases}
        dec = decide_pair(res["OD"], res["OS"], q["OD"], q["OS"], self.cfg)
        refractive = {e: decide_refractive(res[e], res[e + "_ph"], refractive_cfg()) for e in EYES} if "OD_ph" in self.phases else None
        self.result = {"schema_version": "1.1", "module": "visual_acuity", "disclaimer": "research prototype, not a diagnosis", "distance_mm": self.distance_mm,
                       "px_per_mm": round(self.px_per_mm, 3), "measurable_logmar": [self.lo, self.hi], "wears_correction": self.wears_correction, "results": res, "quality": q, "decision": dec,
                       "refractive": refractive, "trials": {e: self.est[e].history for e in self.phases}, "response_ms": self.rts,
                       "versions": {"decision": self.cfg["version"], "status": self.cfg["status"]}}
        self.result["summary"] = va_summary(self.result)


class VAApi:
    """واجهة اختبار حدة البصر (مشتركة بين الخادم المستقل والمنصة): handle(method, path, body) ← (code, bytes, content-type) أو None إن لم يكن المسار لها."""

    def __init__(self, out_dir: Path, seed: int = 1, oracle: bool = False, vendor_dir: Path | None = None, station_file: Path | None = None):
        self.out_dir, self.seed, self.oracle = Path(out_dir), seed, oracle
        self.station_file = Path(station_file) if station_file else Path("app_data/station.json")
        self.vendor_dir = Path(vendor_dir) if vendor_dir else Path("app_data/vendor")
        self.s: Session | None = None
        self.lock = threading.Lock()

    @staticmethod
    def _j(obj, code=200):
        return code, json.dumps(obj).encode(), "application/json"

    def handle(self, method: str, path: str, body: dict | None = None):
        with self.lock:
            s = self.s
            if method == "GET":
                if path == "/api/station":
                    if self.station_file.is_file():
                        return 200, self.station_file.read_bytes(), "application/json"
                    return self._j({}, 200)
                if path.startswith("/vendor/"):
                    rel = path[len("/vendor/"):].split("?")[0]
                    f = (self.vendor_dir / rel)
                    if ".." in rel or not rel or not f.is_file() or self.vendor_dir.resolve() not in f.resolve().parents:
                        return self._j({"error": "not found"}, 404)
                    ct = {".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm"}.get(f.suffix, "application/octet-stream")
                    return 200, f.read_bytes(), ct
                if path.startswith("/farpoint.png"):
                    from urllib.parse import parse_qs, urlparse
                    q = {k: v[0] for k, v in parse_qs(urlparse(path).query).items()}
                    try:
                        ppm, st, o = float(q["px_per_mm"]), float(q["stroke_mm"]), q.get("o", "right")
                        if not (1.0 <= ppm <= 30.0 and 0.3 <= st <= 30 and o in ORIENTATIONS):
                            raise ValueError("out of range")
                        return 200, cv2.imencode(".png", landolt_c(st * ppm, o))[1].tobytes(), "image/png"
                    except (KeyError, ValueError):
                        return self._j({"error": "bad parameters"}, 400)
                if path == "/api/trial" and s:
                    return self._j(s.trial())
                if path.startswith("/trial.png") and s and s.pending:
                    return 200, s.png(), "image/png"
                return None
            if path == "/api/distance":
                b = body or {}
                try:
                    if b.get("calibrate_mm"):
                        return self._j({"f_px": calibrate_f(b["iris_px"], float(b["calibrate_mm"]))})
                    return self._j(estimate_distance(b["iris_px"], float(b["image_w"]), float(b["hfov_deg"]) if b.get("hfov_deg") else None, float(b["f_px"]) if b.get("f_px") else None))
                except (KeyError, ValueError, TypeError):
                    return self._j({"ok": False, "reason": "bad input"}, 400)
            if path == "/api/farpoint":
                out = {}
                for eye in ("OD", "OS"):
                    e = (body or {}).get(eye)
                    if not e:
                        continue
                    try:
                        pts = [(float(a), float(b) / 100.0) for a, b in zip(e["sizes_mm"], e["dist_cm"]) if b not in (None, "")]
                        r = fit_far_point([a for a, _ in pts], [b for _, b in pts])
                    except (KeyError, ValueError, TypeError):
                        r = {"ok": False, "reason": "bad input"}
                    k = classify(r)
                    out[eye] = {**r, "class": k, "summary": farpoint_summary(r, k)}
                return self._j(out)
            if path == "/api/start":
                body = body or {}
                try:
                    self.s = Session(float(body["distance_mm"]), float(body["px_per_mm"]), (int(body.get("screen_w_px", 1920)), int(body.get("screen_h_px", 1080))), self.seed, self.oracle,
                                     bool(body.get("pinhole")), bool(body.get("wears_correction")))
                except (ValueError, KeyError) as e:
                    return self._j({"error": str(e)}, 400)
                return self._j({"ok": True, "range": [self.s.lo, self.s.hi]})
            if path in ("/api/answer", "/api/ready"):
                if s is None:
                    return self._j({"error": "no session"}, 400)
                if path == "/api/ready":
                    s.waiting = False
                    return self._j({"ok": True})
                try:
                    s.answer((body or {}).get("dir"), float((body or {}).get("rt_ms", 0)))
                except (ValueError, KeyError) as e:
                    return self._j({"error": str(e)}, 400)
                if s.result is not None:
                    self.out_dir.mkdir(parents=True, exist_ok=True)
                    (self.out_dir / f"va_{int(s.started)}.json").write_text(json.dumps(s.result, indent=1), encoding="utf-8")
                return self._j({"ok": True})
            return None


def make_server(port: int, out_dir: Path, seed: int = 1, oracle: bool = False) -> ThreadingHTTPServer:
    api = VAApi(out_dir, seed, oracle)

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype="application/json"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, (ROOT / "va_web" / "index.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/farpoint":
                return self._send(200, (ROOT / "va_web" / "farpoint.html").read_bytes(), "text/html; charset=utf-8")
            r = api.handle("GET", self.path)
            self._send(*(r if r else (404, b'{"error": "not found"}', "application/json")))

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            r = api.handle("POST", self.path, json.loads(self.rfile.read(n) or b"{}"))
            self._send(*(r if r else (404, b'{"error": "not found"}', "application/json")))

    return ThreadingHTTPServer(("127.0.0.1", port), H)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--out", default="va_sessions")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    srv = make_server(a.port, Path(a.out), a.seed)
    print(f"افتح http://127.0.0.1:{a.port}  (Ctrl+C للإيقاف)")
    srv.serve_forever()
