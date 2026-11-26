"""منصة الفحص (واجهة المستخدم): خادم محلي يرفع صورة أو فيديو، يحلله بالنواة نفسها (core/)، ويعرض نتيجة واضحة بلغة بسيطة. يضم اختبار حدة البصر.

    python -m tools.app.server [--weights model_best_1.onnx] [--port 8765] [--lan]

`--lan` يتيح الدخول من هاتف على الشبكة نفسها (يفتح الصفحة ويلتقط بكاميرا الهاتف). الافتراضي الجهاز المحلي فقط. تُحفظ الجلسات في app_data/ (خارج git)
ويحذفها المستخدم بزر. لا حساب في الصفحة: كل المعالجة والنصوص في بايثون (core/report/plain_text.py).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import socket
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from core.report.plain_text import photo_summary, video_summary
from tools.app.platform_api import PlatformApi
from tools.va_server import VAApi

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
MAX_UPLOAD = 3 * 1024 ** 3
ID_RE = re.compile(r"^[0-9a-f]{12}$")
FILES_OK = {"overlay.jpg", "input_preview.jpg"}


def find_weights(arg: str | None) -> Path:
    cands = [Path(arg)] if arg else [Path("models/model_best_1.onnx"), *sorted(Path(".").glob("*.onnx")), *sorted(Path("dist").glob("*.onnx"))]
    for c in cands:
        if c.exists():
            return c
    raise SystemExit("لم يُعثر على ملف النموذج (.onnx). مرّر --weights المسار/model_best_1.onnx")


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "127.0.0.1"


class _Server(ThreadingHTTPServer):
    request_queue_size = 128                                                      # الافتراضي 5 يُسقط اتصالات متزامنة (تحميل صفحة بعشرات الملفات)
    daemon_threads = True


class Jobs:
    """مهام التحليل: حالة وتقدم ونتيجة، مخزنة في مجلد لكل مهمة (summary.json)."""

    def __init__(self, data: Path, weights: Path, workers: int | None, runner=None):
        self.data, self.weights, self.workers = Path(data), Path(weights), workers
        self.data.mkdir(parents=True, exist_ok=True)
        self.state: dict[str, dict] = {}
        self.video_slot = threading.Semaphore(1)
        self.runner = runner or self._run_real

    def new(self, kind: str) -> str:
        jid = uuid.uuid4().hex[:12]
        (self.data / jid).mkdir(parents=True)
        self.state[jid] = {"id": jid, "kind": kind, "status": "uploading", "progress": 0.0, "created": time.time()}
        return jid

    def dir(self, jid: str) -> Path:
        return self.data / jid

    def get(self, jid: str) -> dict | None:
        if jid in self.state:
            return self.state[jid]
        f = self.dir(jid) / "summary.json"
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
        return None

    def start(self, jid: str, opts: dict) -> None:
        threading.Thread(target=self._work, args=(jid, opts), daemon=True).start()

    def _set(self, jid: str, **kw) -> None:
        self.state[jid].update(kw)

    def _work(self, jid: str, opts: dict) -> None:
        st = self.state[jid]
        try:
            self._set(jid, status="running", progress=0.02)
            if st["kind"] == "video":
                with self.video_slot:
                    summary = self.runner(self, jid, opts)
            else:
                summary = self.runner(self, jid, opts)
            self._set(jid, status="done", progress=1.0, **summary)
        except Exception as e:                                                    # نعرض سبباً مفهوماً ولا نكشف تتبع الاستثناء
            self._set(jid, status="error", error=friendly_error(e), error_detail=f"{type(e).__name__}: {e}"[:300])
        (self.dir(jid) / "summary.json").write_text(json.dumps({k: v for k, v in self.state[jid].items()}, ensure_ascii=False, default=float), encoding="utf-8")

    # ---- المعالجة الحقيقية
    def _run_real(self, jobs, jid: str, opts: dict) -> dict:
        d = self.dir(jid)
        src = next(d.glob("input.*"))
        if self.state[jid]["kind"] == "photo":
            from bench.run_photo import run as run_photo
            ppm = None
            if opts.get("sticker_mm"):
                import cv2
                from core.calibration.sticker import sticker_scale
                st = sticker_scale(cv2.imread(str(src), cv2.IMREAD_GRAYSCALE), float(opts["sticker_mm"]))
                if st is None:
                    raise ValueError("sticker_not_found")
                ppm = st.px_per_mm
            try:
                doc = run_photo(src, self.weights, ppm, d)
            except SystemExit as e:
                raise ValueError(f"unreadable image: {e}")
            out = photo_summary(doc)
            out["files"] = {"overlay": "overlay.jpg"} if (d / "overlay.jpg").exists() else {}
            return out
        from bench.run_video import run as run_video
        from core.io.video_frames import default_workers, labels_factory
        from core.perception.onnx_segmenter import load_segmenter
        seg = load_segmenter(self.weights)
        stride = 2 if opts.get("fast", True) else 1
        t0 = time.time()

        def prog(n, total):
            if total:
                f = min(n / total, 0.99)
                el = time.time() - t0
                self._set(jid, progress=0.03 + 0.95 * f, eta_s=(el / n * (total - n)) if n else None)
        res = run_video(str(src), seg.labels, d, None, None, stride, True, None, False, workers=self.workers or default_workers(), label_factory=labels_factory(self.weights), on_progress=prog)
        out = video_summary(res)
        out["files"] = {}
        return out


def friendly_error(e: Exception) -> str:
    m = str(e).lower()
    if "sticker_not_found" in m:
        return "لم نجد دائرة المعايرة في الصورة. تأكد أنها ظاهرة ومواجهة للكاميرا، أو أعد التحليل بدونها."
    if "cannot open" in m or "opencv cannot decode" in m or "no frames" in m or "video file" in m:
        return "تعذّر فتح الفيديو. جرّب ملفاً آخر أو سجّل بصيغة MP4."
    if "unreadable image" in m:
        return "تعذّر فتح الصورة. اختر صورة JPG أو PNG."
    if "scale" in m or "limbus" in m:
        return "لم نجد عينين واضحتين. قرّب الهاتف وحسّن الإضاءة."
    return "تعذّرت المعالجة. أعد المحاولة بصورة أو فيديو أوضح."


STATIC_EXT = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json", ".ico": "image/x-icon", ".webmanifest": "application/manifest+json", ".woff2": "font/woff2"}


def make_app(data: Path, weights: Path, workers: int | None = None, lan: bool = False, port: int = 0, runner=None, host: str | None = None,
             pin: str | None = None, segmenter=None, analyzer=None) -> tuple[ThreadingHTTPServer, Jobs]:
    jobs = Jobs(data, weights, workers, runner)
    plat = PlatformApi(Path(data), weights, segmenter=segmenter, analyzer=analyzer, pin=pin)
    va = VAApi(Path(data) / "va", vendor_dir=Path(data) / "vendor", station_file=Path(data) / "station.json")
    web = HERE / "web"
    page = (web / "index.html").read_bytes()
    classic_page = (web / "classic.html").read_bytes()
    va_page = (ROOT / "tools" / "va_web" / "index.html").read_bytes()
    fp_page = (ROOT / "tools" / "va_web" / "farpoint.html").read_bytes()

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = 60                                                              # اتصال خامل لا يحجز خيطاً إلى الأبد

        def log_message(self, *a):
            pass

        def _send(self, code, body: bytes, ctype="application/json", extra: dict | None = None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            if "Cache-Control" not in (extra or {}):
                self.send_header("Cache-Control", "no-store")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False, default=float).encode())

        def do_GET(self):
            u = urlparse(self.path)
            p = u.path
            if p in ("/", "/index.html"):
                return self._send(200, page, "text/html; charset=utf-8")
            if p == "/classic":
                return self._send(200, classic_page, "text/html; charset=utf-8")
            if p.startswith("/static/"):
                f = (web / p[len("/static/"):]).resolve()
                if web.resolve() in f.parents and f.suffix in STATIC_EXT and f.is_file():
                    st = f.stat()
                    etag = f'"{st.st_mtime_ns:x}-{st.st_size:x}"'
                    if self.headers.get("If-None-Match") == etag:                  # لا إعادة تنزيل للملفات غير المتغيرة (أسرع على الهاتف)
                        self.send_response(304)
                        self.send_header("ETag", etag)
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    return self._send(200, f.read_bytes(), STATIC_EXT[f.suffix], {"Cache-Control": "no-cache", "ETag": etag})
                return self._json({"error": "not found"}, 404)
            if p.startswith("/api/p/"):
                r = plat.handle("GET", self.path, self.headers, b"", self.client_address[0])
                return self._send(r[0], r[1], r[2], r[3])
            if p.startswith("/api/") and not plat.authed(self.headers):
                return self._json({"error": "auth_required"}, 401)
            if p == "/va":
                return self._send(200, va_page, "text/html; charset=utf-8")
            if p == "/farpoint":
                return self._send(200, fp_page, "text/html; charset=utf-8")
            if p == "/api/info":
                return self._json({"lan_url": f"http://{lan_ip()}:{self.server.server_address[1]}" if lan else None})
            if p == "/api/recent":
                items = []
                for f in sorted(jobs.data.glob("*/summary.json"), key=lambda x: x.stat().st_mtime, reverse=True)[:12]:
                    s = json.loads(f.read_text(encoding="utf-8"))
                    if s.get("status") == "done":
                        items.append({"id": s["id"], "kind": s["kind"], "created": s["created"], "level": s["overall"]["level"], "title": s["overall"]["title"]})
                return self._json(items)
            m = re.match(r"^/api/job/([0-9a-f]{12})$", p)
            if m:
                j = jobs.get(m.group(1))
                return self._json(j, 200) if j else self._json({"error": "not found"}, 404)
            m = re.match(r"^/files/([0-9a-f]{12})/([\w.]+)$", p)
            if m and m.group(2) in FILES_OK and (jobs.dir(m.group(1)) / m.group(2)).exists():
                return self._send(200, (jobs.dir(m.group(1)) / m.group(2)).read_bytes(), "image/jpeg")
            r = va.handle("GET", self.path)
            if r:
                return self._send(*r)
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            u = urlparse(self.path)
            p = u.path
            n = int(self.headers.get("Content-Length", 0))
            if p.startswith("/api/p/"):
                if n > 600 * 1024 ** 2:
                    return self._json({"error": "too large"}, 413)
                body = bytearray()
                while len(body) < n:
                    chunk = self.rfile.read(min(1 << 20, n - len(body)))
                    if not chunk:
                        return self._json({"error": "upload interrupted"}, 400)
                    body += chunk
                r = plat.handle("POST", self.path, self.headers, bytes(body), self.client_address[0])
                return self._send(r[0], r[1], r[2], r[3])
            if p.startswith("/api/") and not plat.authed(self.headers):
                return self._json({"error": "auth_required"}, 401)
            if p == "/api/upload":
                q = parse_qs(u.query)
                kind = (q.get("kind") or [""])[0]
                if kind not in ("photo", "video") or n <= 0 or n > MAX_UPLOAD:
                    return self._json({"error": "bad upload"}, 400)
                ext = ".mp4" if kind == "video" else ".jpg"
                nm = (self.headers.get("X-Filename") or "").lower()
                if re.search(r"\.(png|jpe?g|webp|heic|bmp|mov|mp4|m4v|avi|mkv|webm|3gp)$", nm):
                    ext = "." + nm.rsplit(".", 1)[1]
                jid = jobs.new(kind)
                with open(jobs.dir(jid) / f"input{ext}", "wb") as f:
                    left = n
                    while left > 0:
                        chunk = self.rfile.read(min(1 << 20, left))
                        if not chunk:
                            break
                        f.write(chunk)
                        left -= len(chunk)
                if left > 0:
                    shutil.rmtree(jobs.dir(jid), ignore_errors=True)
                    jobs.state.pop(jid, None)
                    return self._json({"error": "upload interrupted"}, 400)
                jobs.start(jid, {"sticker_mm": (q.get("sticker") or [None])[0], "fast": (q.get("fast") or ["1"])[0] != "0"})
                return self._json({"id": jid})
            raw = self.rfile.read(n) if n else b"{}"
            m = re.match(r"^/api/delete/([0-9a-f]{12})$", p)
            if m:
                shutil.rmtree(jobs.dir(m.group(1)), ignore_errors=True)
                jobs.state.pop(m.group(1), None)
                return self._json({"ok": True})
            r = va.handle("POST", p, json.loads(raw or b"{}"))
            if r:
                return self._send(*r)
            self._json({"error": "not found"}, 404)

    srv = _Server((host or ("0.0.0.0" if lan else "127.0.0.1"), port), H)
    srv.daemon_threads = True
    srv.plat = plat
    return srv, jobs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--weights")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data", default="app_data")
    ap.add_argument("--workers", type=int)
    ap.add_argument("--lan", action="store_true", help="السماح بالدخول من أجهزة الشبكة المحلية (الهاتف)")
    ap.add_argument("--https", action="store_true", help="اتصال آمن بشهادة ذاتية التوقيع: شرط تشغيل الكاميرا من متصفح الهاتف")
    ap.add_argument("--pin", help="رمز دخول للمنصة (موصى به مع --lan)")
    a = ap.parse_args()
    w = find_weights(a.weights)
    srv, _ = make_app(Path(a.data), w, a.workers, a.lan or a.https, a.port, pin=a.pin)
    scheme = "http"
    if a.https:
        from tools.app.tls import ensure_cert, wrap_server
        crt, key = ensure_cert(Path(a.data) / "tls", [lan_ip()])
        wrap_server(srv, crt, key)
        scheme = "https"
    print(f"النموذج: {w}")
    hc = srv.plat.selfcheck()
    srv.plat._health = hc
    print("الفحص الذاتي: " + " | ".join(f"{c['name']} {'✓' if c['ok'] else '✗'}{(' ' + c['detail']) if c['detail'] else ''}" for c in hc["checks"]))
    print(f"افتح: {scheme}://127.0.0.1:{a.port}")
    if a.lan or a.https:
        print(f"من الهاتف (الشبكة نفسها): {scheme}://{lan_ip()}:{a.port}" + ("  (سيحذّر المتصفح من الشهادة: تابع بـ «متقدم ← متابعة»)" if a.https else ""))
    if (a.lan or a.https) and not a.pin:
        print("تنبيه: لا رمز دخول (--pin) والمنصة مفتوحة لكل من في الشبكة.")
    print("Ctrl+C للإيقاف")
    srv.serve_forever()
