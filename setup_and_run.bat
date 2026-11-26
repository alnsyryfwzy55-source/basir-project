@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
rem تثبيت وتشغيل منصة بصير بنقرة واحدة. الاستعمال: setup_and_run.bat [رمز الدخول]   (الافتراضي 1234)
rem يحتاج Python 3.11 أو أحدث. النموذج في models\model_best_1.onnx.

where python >nul 2>nul
if errorlevel 1 (
  echo [خطأ] Python غير مثبت. نزّله من python.org وفعّل خيار Add Python to PATH ثم أعد التشغيل.
  pause & exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
  echo [1/4] إنشاء بيئة بايثون...
  python -m venv .venv || ( echo [خطأ] تعذّر إنشاء البيئة & pause & exit /b 1 )
)
call ".venv\Scripts\activate.bat"
if not exist ".venv\.basir_ok" (
  echo [2/4] تثبيت المتطلبات (مرة واحدة، دقيقة أو اثنتان)...
  python -m pip install --upgrade pip -q
  pip install -r requirements-platform.txt -q || pip install numpy opencv-python-headless scipy PyYAML cryptography -q
  if errorlevel 1 ( echo [خطأ] فشل التثبيت. تحقق من الإنترنت. & pause & exit /b 1 )
  echo ok> ".venv\.basir_ok"
)
set "MODEL="
if exist "models\model_best_1.onnx" set "MODEL=models\model_best_1.onnx"
if not defined MODEL (
  echo [خطأ] لم أجد models\model_best_1.onnx.
  pause & exit /b 1
)
if not exist "app_data\vendor\mediapipe\vision_bundle.mjs" (
  echo [3/4] تنزيل مكتبة الوجه لاختبار قصر النظر (اختياري، مرة واحدة)...
  python -m tools.fetch_mediapipe || echo تخطيت: اختبار قصر النظر لن يعمل حتى تنزّلها لاحقاً بالأمر: python -m tools.fetch_mediapipe
)
set "PIN=1234"
if not "%~1"=="" set "PIN=%~1"
echo [4/4] تشغيل المنصة. رمز الدخول: %PIN%
echo   على هذا الحاسوب: https://127.0.0.1:8765
echo   من الهاتف: الرابط الثاني الذي سيظهر أدناه (الشبكة نفسها)، وتابع رغم تحذير الشهادة.
echo   إن لم يفتح الهاتف الرابط: اسمح لبايثون في جدار حماية ويندوز (الشبكات الخاصة).
start "" cmd /c "timeout /t 5 >nul & start https://127.0.0.1:8765"
python -m tools.app.server --weights "%MODEL%" --https --pin %PIN%
pause
