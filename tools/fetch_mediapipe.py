"""تنزيل مكتبة MediaPipe Tasks Vision ونموذج الوجه **مرة واحدة** إلى app_data/vendor/mediapipe (خارج git)، لتعمل صفحات الكاميرا دون إنترنت بعدها.

    python -m tools.fetch_mediapipe [--dir app_data/vendor/mediapipe]

المصدر: حزمة npm الرسمية @mediapipe/tasks-vision (Apache-2.0) مع التحقق من بصمتها (sha512 من سجل npm)، ونموذج face_landmarker الرسمي من storage.googleapis.com.
تُستعمل فقط في المتصفح محلياً لتحديد معالم الوجه والقزحية؛ لا يُرسَل أي إطار فيديو خارج الجهاز.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import tarfile
import urllib.request
from pathlib import Path

PKG = "https://registry.npmjs.org/@mediapipe/tasks-vision/"
MODEL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
KEEP = {"package/vision_bundle.mjs": "vision_bundle.mjs", "package/wasm/vision_wasm_internal.js": "wasm/vision_wasm_internal.js",
        "package/wasm/vision_wasm_internal.wasm": "wasm/vision_wasm_internal.wasm", "package/wasm/vision_wasm_module_internal.js": "wasm/vision_wasm_module_internal.js",
        "package/wasm/vision_wasm_module_internal.wasm": "wasm/vision_wasm_module_internal.wasm"}


def fetch(dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    meta = json.load(urllib.request.urlopen(PKG + "latest"))
    tgz = urllib.request.urlopen(meta["dist"]["tarball"]).read()
    algo, _, b64 = meta["dist"]["integrity"].partition("-")
    if base64.b64encode(hashlib.new(algo, tgz).digest()).decode() != b64:
        raise SystemExit("بصمة الحزمة لا تطابق سجل npm؛ لن تُستعمل")
    with tarfile.open(fileobj=io.BytesIO(tgz)) as t:
        for src, rel in KEEP.items():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(t.extractfile(src).read())
    (dest / "face_landmarker.task").write_bytes(urllib.request.urlopen(MODEL).read())
    (dest / "VERSION.txt").write_text(f"@mediapipe/tasks-vision {meta['version']} (Apache-2.0)\n{MODEL}\n", encoding="utf-8")
    print(f"تم: {dest} ({meta['version']})")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="app_data/vendor/mediapipe")
    fetch(Path(ap.parse_args().dir))
