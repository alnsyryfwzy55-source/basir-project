# تطبيق التصوير (Android، Kotlin/Camera2)

يغطي FR-01 إلى FR-03 للمرحلة 0، وأُضيف منطق FR-04 وFR-05 وFR-20 كوحدات Kotlin نقية.

**حالة البنود (بصراحة):**
- FR-04: `LiveQuality.kt` (وضوح/إضاءة/تشبع) مُصرَّف ومتطابق مع بايثون. **غير موصول بخط الكاميرا** (يحتاج مخرج YUV ثالثاً، ودمجه مع 4K/60 قد لا يدعمه الهاتف: يُقرَّر على الجهاز). فحص وجود الوجه/المسافة غير منفَّذ.
- FR-05: `SessionCrypto.kt` (AES-256-GCM + تغليف RSA-OAEP) مُصرَّف ويفكّه بايثون. **غير موصول بنهاية الجلسة ولا يوجد رفع**: المفتاح العام والخادم قراران مفتوحان (docs/privacy_policy.md). معرّف الجلسة صار عشوائياً.
- FR-20: `AuditChain.kt` يكتب `audit.jsonl` المسلسل في الجلسة ويتحقق منه `core/io/audit_log.verify`. سطور التدقيق موصولة في `CameraController` (غير مُصرَّف).

## ماذا يفعل
1. يختار الكاميرا الخلفية ذات أطول بعد بؤري تدعم 4K/60 وMANUAL_SENSOR ومستوى FULL أو LEVEL_3.
2. تهيئة تلقائية `settle_s` ثانية مع الفلاش مضاءً، ثم ينتظر استقرار التعريض والتركيز.
3. يحسب القفل (`LockPolicy`): تعريض ≤ 4 مللي ثانية وISO ≤ 400، وإلا يرفض الجلسة بدل تسجيل داكن.
4. قفل يدوي كامل: تعريض، ISO، تركيز، توازن أبيض بمصفوفة وكسب ثابتين، وإيقاف التثبيت الرقمي، وتقليل الضجيج.
   التثبيت البصري OIS يتبع `lock.ois` في البروتوكول (`device_default` افتراضياً، ويُسجَّل في البيان).
5. لا يبدأ التسجيل قبل أن تُرجع الكاميرا القيم المقفلة نفسها في 30 إطاراً متتالياً.
6. تسجيل HEVC بأعلى معدل بت في البروتوكول، وسطر لكل إطار في `capture_frames.jsonl`.
7. ينتج `session.json` (المخطط 1.0، مع SHA-256 لكل ملف).

## التحقق على الحاسوب
```
python -m bench.capture_gate session.json capture_frames.jsonl --video-frames N
```
يقيس: ثبات القفل (100%)، السرعة (59 أو أكثر)، المفقود (1% أو أقل)، وتطابق عدد الإطارات مع الفيديو.
`N` من `ffprobe -count_frames -select_streams v -show_entries stream=nb_read_frames`.

## ما تحقق منه فعلاً (وما لم يُتحقق منه)
- مُصرَّف ومُشغَّل بمصرّف Kotlin 2.0.21: `LockPolicy.kt` و`FrameLine.kt` و`LiveQuality.kt` و`AuditChain.kt` و`SessionCrypto.kt` (`capture_app/tools/verify_pure_kotlin.sh` يولّد عيّنات التطابق في `samples/`). سطور `FrameLine` تُقرأ بنجاح في محلل Python.
- **لم يُصرَّف ولم يُجرَّب على جهاز:** `CameraController.kt` و`MainActivity.kt` و`SessionManifest.kt` و`Protocol.kt` (عُدِّلت هذه الجلسة دون إمكانية تصريفها: خطر أخطاء بناء، والمسار الوحيد للتأكد GitHub Actions أو Android Studio) (تحتاج Android SDK). اعتبرها مسودة حتى أول تشغيل ناجح على الهاتف المرجع.
- اختبار JUnit في `app/src/test` يُشغَّل من Android Studio.

## البناء
افتح مجلد `capture_app` في Android Studio (ينشئ gradle wrapper)، ثم Run على الهاتف. بعد تعديل `configs/protocol_v1.yaml`:
`python capture_app/tools/sync_protocol.py`.
ملفات الجلسة في `Android/data/com.eyescreening.capture/files/sessions/<id>/`.

## قرارات مفتوحة (لا تُحسم من دون قرار مكتوب)
- تصحيح التشوّه العدسي (DISTORTION_CORRECTION) لم يُلمس. يؤثر على الهندسة ويحتاج قراراً.
- ضبط تركيز يدوي حاد بصرياً: التطبيق يقفل ما اختاره الضبط التلقائي. لا يوجد تلوين الحواف (focus peaking) بعد.
- تحديد العدسة المقرِّبة يعتمد على ما يكشفه الهاتف من عدسات منطقية. على بعض الأجهزة تلزم العدسات الفيزيائية.
- الرفع المشفر: المفتاح والنقطة الخادمية لم تُحدَّدا (NFR-06). مفتاح `samples/TEST_ONLY_rsa_*.pem` للاختبار فقط ولا يُستعمل مع بيانات حقيقية.

> **تحديث 2026-11-18:** بناء GitHub Actions (التشغيل 2 على الفرع ccr-f0382686-3d8vog) نجح: كل Kotlin بما فيه CameraController صُرِّف واجتاز اختبار JUnit وأنتج APK. هذا يثبت التصريف فقط، **لم يُجرَّب على جهاز**.

## بناء APK بلا بيئة أندرويد (GitHub Actions)
بعد رفع المستودع إلى GitHub: تبويب Actions ← build-apk ← آخر تشغيل ← Artifacts ← `eye-capture-debug-apk`، وحمّل `app-debug.apk` ثم ثبّته على الهاتف (يلزم السماح بالتثبيت من مصدر غير معروف). الملف موقَّع بمفتاح تصحيح الأخطاء، للتجربة فقط.
المسار شُغِّل ونجح بعد استبدال خطوة setup-android بـ SDK المثبّت مسبقاً على ubuntu-latest.
