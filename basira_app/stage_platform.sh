#!/usr/bin/env bash
# يجهّز نسخة من نواة المنصة والنموذج داخل assets التطبيق (ADR-39). شغّله من أي مكان قبل gradle.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
REPO="$(cd "$HERE/.." && pwd)"
OUT="$HERE/app/src/main/assets/basira_root"
rm -rf "$OUT"
mkdir -p "$OUT/capture_app/app/src/main/assets/exams" "$OUT/models"
cp -r "$REPO/core" "$REPO/configs" "$REPO/tools" "$OUT/"
cp "$REPO/capture_app/app/src/main/assets/exams/primary_gaze.json" "$OUT/capture_app/app/src/main/assets/exams/"
cp "$REPO/models/model_best_1.onnx" "$OUT/models/"
find "$OUT" -name "__pycache__" -type d -prune -exec rm -rf {} +
find "$OUT" -name "*.pyc" -delete
# مكتبة MediaPipe ونموذج الوجه لاختبار قصر النظر: تُنزَّل بتحقق البصمة (tools/fetch_mediapipe.py) وتُضمَّن ليعمل الاختبار دون إنترنت
(cd "$REPO" && python3 -m tools.fetch_mediapipe --dir "$OUT/vendor_seed/mediapipe")
# ملفات لا يحتاجها التشغيل على الهاتف
rm -rf "$OUT/tools/check_video.py" "$OUT/tools/export_onnx.py" "$OUT/tools/fetch_mediapipe.py" "$OUT/tools/make_target_pdf.py"
du -sh "$OUT"
