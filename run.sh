#!/usr/bin/env bash
# تثبيت وتشغيل منصة بصير بنقرة واحدة (لينكس وماك). الاستعمال: ./run.sh [رمز الدخول]
# BASIR_SETUP_ONLY=1 ./run.sh   ← يجهّز ويتحقق ثم يخرج دون تشغيل الخادم.
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
command -v "$PY" >/dev/null || { echo "[خطأ] Python غير مثبت (يلزم 3.11+)"; exit 1; }
if [ ! -x .venv/bin/python ]; then echo "[1/4] إنشاء بيئة بايثون..."; "$PY" -m venv .venv; fi
# shellcheck disable=SC1091
source .venv/bin/activate
if [ ! -f .venv/.basir_ok ]; then
  echo "[2/4] تثبيت المتطلبات (مرة واحدة)..."
  python -m pip install --upgrade pip -q
  pip install -r requirements-platform.txt -q || pip install numpy opencv-python-headless scipy PyYAML cryptography -q
  touch .venv/.basir_ok
fi
MODEL=""
[ -f models/model_best_1.onnx ] && MODEL="models/model_best_1.onnx"
if [ -z "$MODEL" ]; then echo "[خطأ] لم أجد models/model_best_1.onnx."; exit 1; fi
python - <<'PY'
import cv2, numpy, scipy, yaml, cryptography  # تحقق من التثبيت
from tools.app.platform_api import PlatformApi
print("المتطلبات سليمة")
PY
if [ ! -f app_data/vendor/mediapipe/vision_bundle.mjs ]; then
  echo "[3/4] تنزيل مكتبة الوجه لاختبار قصر النظر (اختياري)..."
  python -m tools.fetch_mediapipe || echo "تخطيت: نزّلها لاحقاً بـ: python -m tools.fetch_mediapipe"
fi
[ "${BASIR_SETUP_ONLY:-0}" = "1" ] && { echo "جاهز (وضع التجهيز فقط)"; exit 0; }
PIN="${1:-1234}"
echo "[4/4] تشغيل المنصة. رمز الدخول: $PIN"
exec python -m tools.app.server --weights "$MODEL" --https --pin "$PIN"
