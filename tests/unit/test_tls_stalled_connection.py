"""انحدار: اتصال TLS فارغ (preconnect كروم) لا يجمّد الخادم ولا يُفشل الطلبات الأخرى (كان يسبب «Failed to fetch dynamically imported module» على الهاتف)."""
import socket
import ssl
import threading
import urllib.request
from pathlib import Path

from tools.app.server import make_app
from tools.app.tls import ensure_cert, wrap_server


def test_stalled_connections_do_not_block_tls_requests(tmp_path):
    srv, _ = make_app(tmp_path, Path("w.onnx"), port=0, host="127.0.0.1", segmenter=object())
    crt, key = ensure_cert(tmp_path / "tls", ["127.0.0.1"])
    wrap_server(srv, crt, key)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    stalled = [socket.create_connection(("127.0.0.1", port)) for _ in range(6)]
    ctx = ssl._create_unverified_context()
    ok = []

    def get():
        with urllib.request.urlopen(f"https://127.0.0.1:{port}/static/js/main.js", context=ctx, timeout=8) as r:
            ok.append(r.status == 200 and len(r.read()) > 100)

    threads = [threading.Thread(target=get) for _ in range(30)]
    [t.start() for t in threads]
    [t.join(timeout=15) for t in threads]
    for s in stalled:
        s.close()
    srv.shutdown()
    assert len(ok) == 30 and all(ok)


def test_static_files_support_conditional_requests(tmp_path):
    srv, _ = make_app(tmp_path, Path("w.onnx"), port=0, host="127.0.0.1", segmenter=object())
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    r = urllib.request.urlopen(base + "/static/css/app.css")
    etag = r.headers["ETag"]
    assert etag and r.headers.get_all("Cache-Control") == ["no-cache"]
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/static/css/app.css", headers={"If-None-Match": etag}))
        raise AssertionError("expected 304")
    except urllib.error.HTTPError as e:
        assert e.code == 304
    srv.shutdown()
