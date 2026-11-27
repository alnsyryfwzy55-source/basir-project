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


class _Tee:
    """يكتب كل ما يصل إلى stderr في ملف سجل أيضاً، ليُعرض في الإعدادات عند وقوع عطل."""

    def __init__(self, a, b):
        self.a, self.b = a, b

    def write(self, s):
        try:
            self.b.write(s)
        except Exception:
            pass
        return self.a.write(s)

    def flush(self):
        for f in (self.a, self.b):
            try:
                f.flush()
            except Exception:
                pass

    def __getattr__(self, k):
        return getattr(self.a, k)


def _diag(data: Path) -> None:
    """سجل أخطاء بايثون (diag.log) وتتبع الأعطال الأصلية (faulthandler) في مجلد البيانات."""
    try:
        import faulthandler

        data.mkdir(parents=True, exist_ok=True)
        f = data / "diag.log"
        if f.is_file() and f.stat().st_size > 200_000:
            f.write_text(f.read_text(encoding="utf-8", errors="replace")[-50_000:], encoding="utf-8")
        fh = open(f, "a", buffering=1, encoding="utf-8")
        fh.write("\n--- start ---\n")
        faulthandler.enable(fh, all_threads=True)
        sys.stderr = _Tee(sys.stderr, fh)
    except Exception:
        pass                                                    # التشخيص اختياري: لا يمنع تشغيل المنصة


def start(root: str, data: str, port: int = 8765) -> int:
    """يشغّل الخادم في خيط خلفي ويعيد المنفذ الفعلي. استدعاء ثانٍ يعيد المنفذ نفسه."""
    global _srv
    if _srv is not None:
        return _srv.server_address[1]
    _diag(Path(data))
    os.environ.setdefault("BASIR_MAX_WORKERS", "2")          # ذاكرة الهاتف: نسختان من المقسِّم كحد أقصى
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

    threading.Thread(target=srv.serve_forever, daemon=True, name="basir-http").start()
    threading.Thread(target=_health, daemon=True, name="basir-selfcheck").start()
    _srv = srv
    return srv.server_address[1]
