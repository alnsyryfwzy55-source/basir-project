#!/usr/bin/env bash
# اختبار تثبيت وتشغيل حقيقي على محاكي أندرويد (يُستدعى من CI داخل android-emulator-runner).
set -u
APK="$1"; OUT="$2"; PKG=com.eyescreening.basir
mkdir -p "$OUT"
adb logcat -c
echo "== install" | tee "$OUT/result.txt"
if ! adb install -r "$APK" 2>&1 | tee "$OUT/install.txt" | grep -q Success; then
  echo "INSTALL_FAILED" | tee -a "$OUT/result.txt"; adb logcat -d -s PackageManager:* PackageInstaller:* > "$OUT/logcat_install.txt"; cat "$OUT/install.txt"; exit 1
fi
adb shell pm grant $PKG android.permission.CAMERA || true
adb shell am start -W -n $PKG/.SetupActivity | tee "$OUT/start.txt"
sleep 75
adb exec-out screencap -p > "$OUT/screen.png" || true
PID=$(adb shell pidof $PKG | tr -d '\r')
adb logcat -d > "$OUT/logcat_full.txt"
if [ -z "$PID" ]; then echo "APP_NOT_RUNNING" | tee -a "$OUT/result.txt"; grep -E "FATAL|AndroidRuntime|python|Chaquopy" "$OUT/logcat_full.txt" | tail -40; exit 1; fi
if grep -q "FATAL EXCEPTION" "$OUT/logcat_full.txt"; then echo "CRASH" | tee -a "$OUT/result.txt"; grep -A15 "FATAL EXCEPTION" "$OUT/logcat_full.txt" | head -40; exit 1; fi
echo "RUNNING_OK pid=$PID" | tee -a "$OUT/result.txt"
