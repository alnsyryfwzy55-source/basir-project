"""FR-18/ADR-39: ما يُجهَّز داخل تطبيق الهاتف يكفي لتحليل صورة فعلاً.

الخادم يستورد bench.run_photo وbench.run_video عند الطلب؛ إن لم يُجهَّزا في الـ APK فكل تحليل على الهاتف يفشل
(«تعذّر التحليل») رغم أن كل شيء آخر يعمل. هذا الاختبار يجهّز النسخة بسكربت التجهيز نفسه ويشغّل التحليل منها وحدها.
"""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]

SCRIPT = r'''
import importlib, os, sys
from pathlib import Path
stage = sys.argv[1]
os.chdir(stage); sys.path.insert(0, stage)
import cv2, numpy as np
for m in ("tools.app.server", "tools.app.platform_api", "tools.va_server", "bench.run_photo", "bench.run_video"):
    importlib.import_module(m)
from bench.run_photo import run
from core.perception.onnx_segmenter import load_segmenter
w = Path(stage) / "models" / "model_best_1.onnx"
img = np.full((900, 1200, 3), 170, np.uint8)
for cx in (330, 870):
    cv2.ellipse(img, (cx, 450), (170, 70), 0, 0, 360, (225, 225, 225), -1)
    cv2.circle(img, (cx, 450), 60, (30, 50, 90), -1)
    cv2.circle(img, (cx + 18, 432), 7, (255, 255, 255), -1)
p = Path(stage) / "synthetic_eye.jpg"; cv2.imwrite(str(p), img)
try:
    run(p, w, None, Path(stage) / "out", load_segmenter(w))
except (SystemExit, ValueError):
    pass                                    # صورة اصطناعية بسيطة: يجوز ألا تُقاس، المطلوب ألا يفشل الاستيراد
print("STAGED_OK")
'''


def test_staged_copy_can_analyze_a_photo(tmp_path):
    stage = tmp_path / "stage"
    r = subprocess.run(["bash", str(REPO / "basir_app" / "stage_core.sh"), str(stage)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert (stage / "bench" / "run_photo.py").is_file()
    r = subprocess.run([sys.executable, "-I", "-c", SCRIPT, str(stage)], capture_output=True, text=True, cwd=tmp_path)
    assert "STAGED_OK" in r.stdout, (r.stdout + r.stderr)[-1500:]
