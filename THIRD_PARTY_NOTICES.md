# إشعارات الأطراف الثالثة

المشروع يعتمد على المكونات التالية، ولكل منها ترخيصه الخاص.

| المكوّن | الاستعمال | الترخيص |
| --- | --- | --- |
| **Periorbital Segmentation** (Nahass وآخرون؛ Zenodo 13916845) | بيانات تدريب نموذج التقسيم (لا تُوزَّع هنا) | CC BY 4.0 (يلزم نسب العمل لأصحابه) |
| OpenCV، NumPy، SciPy، PyYAML، cryptography | المعالجة والتشفير | Apache-2.0 / BSD / MIT |
| PyTorch، scikit-image (بيئة التدريب فقط) | التدريب والتقييم | BSD |
| MediaPipe Tasks Vision ونموذج Face Landmarker | كشف معالم الوجه في المتصفح وتطبيق الأندرويد؛ يُنزَّل عند التشغيل أو البناء ولا يُخزَّن هنا | Apache-2.0 |
| AndroidX CameraX وKotlin | التصوير الأصلي في أندرويد | Apache-2.0 |
| Chaquopy | تشغيل بايثون داخل التطبيق | MIT |
| خط **Almarai** وخط **Noto Kufi Arabic** (`tools/app/web/fonts/`) | واجهة الويب | SIL Open Font License 1.1 (النصوص في المجلد نفسه) |
| ONNX Runtime عبر OpenCV DNN | تنفيذ النموذج | Apache-2.0 |

مراجع علمية وأدلة العتبات مذكورة مع مصادرها في `docs/threshold_evidence.md` و`docs/refractive_literature_review.md`.
