# بصير

**بصير** منصة بحثية لفحص أولي للعينين بكاميرا الهاتف وتوعية بصحة العين. تصوّر العينين (بفلاش الهاتف) وتقيس علامات هندسية على الصورة الأصلية، ثم تعطي لكل فحص **«لا مؤشر ظاهر» أو «يُنصح بمراجعة الطبيب» أو «غير حاسم»** مع السبب مكتوباً.

> **نموذج بحثي أولي، وليس جهازاً طبياً ولا أداة تشخيص.** لم تجتز أي بوابة تحقق سريري، والعتبات مسودة لم يجمّدها طبيب عيون، ولم تُجرَّب على مرضى. لا تعتمد نتائجه في قرار علاجي. الحدود الكاملة في [`docs/status.md`](docs/status.md).

*English: Basir is a research prototype for phone-camera eye screening (eyelid height/ptosis, conjunctival redness, manifest strabismus cues, pupil size) plus on-screen tests (visual acuity, myopia, Amsler grid, colour vision). It prefers "inconclusive" over an unsure answer. It is not a medical device and has not undergone clinical validation; see `docs/status.md`.*

## الفحوص

| الفحص | المدخل | ملاحظة |
| --- | --- | --- |
| تدلي الجفن العلوي (MRD1) وارتفاع الجفن | صورة العينين | قياس بالملم تقديري من قطر القزحية |
| احمرار الملتحمة | صورة العينين | مؤشر وخريطة حرارية |
| الحول الظاهر | صورة العينين | الميل الشديد يُحال؛ الحول الخفيف غير حاسم غالباً (انظر الحدود) |
| تفاوت حجم الحدقتين | صورة العينين | تجريبي |
| حدة البصر القريبة، قصر النظر، شبكة أمسلر، رؤية الألوان | شاشة الهاتف | المسافة بالكاميرا الأمامية وحجم الشاشة من الجهاز، بلا بطاقة أو شريط |

كل جلسة تصوير تُقرّر بإجماع عدة صور؛ صورة لا تبلغ مستوى الدقة المطلوب للفحص تُحفظ ولا تدخل ذلك الفحص. القرار «غير حاسم» عند اختلاف الصور أو اتساع هامش الخطأ.

## المعمارية

```
هاتف (كاميرا + فلاش)            نواة بايثون واحدة (core/)
  تصوير موجَّه بمعالم الوجه  ─►  فحص جودة كل صورة ─► تقسيم العين (نموذج ONNX)
                                  ─► قياس هندسي على الصورة الأصلية (حوف، لمعة، جفن)
                                  ─► قرار بقواعد وعتبات في configs/ ─► تقرير + سجل تدقيق
```

- **التعلم العميق للتقسيم فقط**؛ القياس هندسي والقرار بقواعد قابلة للتدقيق (قرار ADR-05).
- **نواة واحدة** يستعملها الخادم والتطبيق والاختبارات (ADR-04). على الهاتف تعمل داخل التطبيق عبر Chaquopy بلا حاسوب (ADR-39).
- **العتبات** في ملفات YAML مرقّمة الإصدار، وكلها مسودة غير مجمّدة سريرياً.
- **الخصوصية:** البيانات تبقى على الجهاز، بمعرّفات مستعارة وبلا اسم، مع سجل تدقيق متسلسل.

## التشغيل

**المنصة على الحاسوب** (Python 3.11+):

```bash
./run.sh              # لينكس/ماك. على ويندوز: setup_and_run.bat
# أو يدوياً:
pip install -r requirements-platform.txt
python -m tools.app.server --weights models/model_best_1.onnx --https --pin 1234
```

يطبع الخادم رابط الحاسوب ورابط الهاتف (الشبكة نفسها)؛ المتصفح يشترط HTTPS لتشغيل الكاميرا.

**تنزيل التطبيق جاهزاً:** [basir.apk](../../releases/latest/download/basir.apk) من صفحة Releases (يُحدَّث آلياً مع كل تعديل). ثبّته على هاتف أندرويد 9 أو أحدث (64 بت)؛ حجمه نحو 120 ميغابايت لأنه يحمل نواة المعالجة والنموذج داخله ليعمل دون إنترنت.

**تطبيق أندرويد (يعمل مستقلاً):** يُبنى بـ GitHub Actions (المهمة `basir-apk`) أو محلياً:

```bash
bash basir_app/stage_platform.sh      # ينسخ النواة والنموذج إلى assets
cd basir_app && gradle :app:assembleDebug
```

## الاختبارات

```bash
pip install -r requirements.txt
python -m pytest -q                 # اختبارات الوحدة والتكامل
python tools/check_traceability.py  # كل متطلب مرتبط باختبار
```

اختبارات المتصفح في `tests/e2e/` (Playwright، يدوية بخادم يعمل).

## بنية المستودع

| المسار | المحتوى |
| --- | --- |
| `core/` | النواة: الجودة، المعايرة، الإدراك (ONNX)، الهندسة، القياس لكل فحص، القرار، التقرير |
| `tools/app/` | المنصة المحلية (خادم + واجهة ويب) و`tools/va_server.py` لاختبارات الشاشة |
| `configs/` | العتبات والبروتوكولات المرقّمة |
| `models/` | نموذج التقسيم `model_best_1.onnx` |
| `basir_app/`، `capture_app/` | تطبيق أندرويد (WebView + Chaquopy) ووحدة التصوير الأصلية (CameraX) |
| `training/`، `synthetic/`، `bench/` | تدريب وتقييم التقسيم، مولّدات اصطناعية، سكربتات المحاكاة والتحقق |
| `tests/` | اختبارات الوحدة والملفات الذهبية والمتصفح |
| `docs/` | المواصفة، الحالة، القرارات، الأدلة والبحوث، سياسة الخصوصية |
| `reports/` | تقارير التقييم والمحاكاة المشار إليها في الوثائق |

## الوثائق

[`docs/status.md`](docs/status.md) ما تحقق وما لم يتحقق · [`docs/specification.md`](docs/specification.md) المتطلبات والمراحل وبوابات النجاح · [`docs/decisions.md`](docs/decisions.md) سجل القرارات · [`docs/clinical_scope_and_validity.md`](docs/clinical_scope_and_validity.md) النطاق السريري · [`docs/privacy_policy.md`](docs/privacy_policy.md) · [`docs/threshold_evidence.md`](docs/threshold_evidence.md) أدلة العتبات · [`docs/data_sources.md`](docs/data_sources.md).

## النموذج والبيانات

نموذج التقسيم دُرّب على مجموعة **Periorbital Segmentation** العامة (Zenodo، CC BY 4.0) بدفاتر في `training/`. لا تُرفع صور أشخاص إلى المستودع. تفاصيل التراخيص في [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## الترخيص

MIT، انظر ملف `LICENSE`. المكتبات الخارجية وتراخيصها في `THIRD_PARTY_NOTICES.md`.
