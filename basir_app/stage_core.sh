#!/usr/bin/env bash
# ينسخ نواة المنصة والنموذج إلى مجلد وجهة (يُستعمل لتجهيز assets التطبيق ولاختبار التجهيز نفسه بلا إنترنت).
#   stage_core.sh <OUT>
# ما يستورده الخادم عند الطلب (bench.run_photo وbench.run_video) يجب أن يكون هنا، وإلا تفشل كل التحليلات على الهاتف.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
OUT="$1"
rm -rf "$OUT"
mkdir -p "$OUT/capture_app/app/src/main/assets/exams" "$OUT/models" "$OUT/bench"
cp -r "$REPO/core" "$REPO/configs" "$REPO/tools" "$OUT/"
cp "$REPO/bench/__init__.py" "$REPO/bench/run_photo.py" "$REPO/bench/run_video.py" "$OUT/bench/"
cp "$REPO/capture_app/app/src/main/assets/exams/primary_gaze.json" "$OUT/capture_app/app/src/main/assets/exams/"
cp "$REPO/models/model_best_1.onnx" "$OUT/models/"
find "$OUT" -name "__pycache__" -type d -prune -exec rm -rf {} +
find "$OUT" -name "*.pyc" -delete
