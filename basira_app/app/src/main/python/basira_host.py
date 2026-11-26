"""تشغيل منصة بصير داخل الهاتف (ADR-39): الخادم المحلي نفسه والنواة نفسها، على 127.0.0.1 فقط.

يستدعيه Kotlin (LocalServer) بعد نسخ النواة والنموذج من assets إلى مجلد التطبيق.
"""
from __future__ import annotations

import os
import shutil
import sys
import threading
from pathlib import Path

_srv = None


def start(root: str, data: str, port: int = 8765) -> int:
    """يشغّل الخادم في خيط خلفي ويعيد المنفذ الفعلي. استدعاء ثانٍ يعيد المنفذ نفسه."""
    global _srv
    if _srv is not None:
        return _srv.server_address[1]
    os.environ.setdefault("BASIRA_MAX_WORKERS", "2")          # ذاكرة الهاتف: نسختان من المقسِّم كحد أقصى
    root_p = Path(root)
    if str(root_p) not in sys.path:
        sys.path.insert(0, str(root_p))
    os.chdir(root_p)
    from tools.app.server import make_app

    seed = root_p / "vendor_seed" / "mediapipe"                 # مكتبة اختبار قصر النظر مضمَّنة في التطبيق
    dest = Path(data) / "vendor" / "mediapipe"
    if seed.is_dir() and not (dest / "vision_bundle.mjs").is_file():
        shutil.copytree(seed, dest, dirs_exist_ok=True)

    weights = root_p / "models" / "model_best_1.onnx"
    last: Exception | None = None
    for p in (port, 0):                                        # المنفذ المعتاد ثم أي منفذ حر
        try:
            srv, _ = make_app(Path(data), weights, 1, False, p, host="127.0.0.1")
            break
        except OSError as e:
            last = e
    else:
        raise last  # type: ignore[misc]

    def _health():
        try:
            srv.plat._health = srv.plat.selfcheck()
        except Exception:                                       # الفحص الذاتي معلوماتي فقط
            pass

    threading.Thread(target=srv.serve_forever, daemon=True, name="basira-http").start()
    threading.Thread(target=_health, daemon=True, name="basira-selfcheck").start()
    _srv = srv
    return srv.server_address[1]
