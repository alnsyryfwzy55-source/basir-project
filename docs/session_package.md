# حزمة الجلسة (المخطط 1.1)

العقد بين تطبيق التصوير ومنصة بصير. ملف zip باسم `<session_id>.zip`:

```
session.json          البيان (انظر أدناه)
shots/<step>_<n>.jpg  الأصول كما التُقطت (EXIF محفوظ)، بلا أي تعديل
crops/<step>_<n>_crop.jpg  المقصوصات المشتقة (اختيارية للمنصة)
```

`session.json`:

| الحقل | المعنى |
| --- | --- |
| `schema_version` | "1.1" |
| `session_id`, `protocol`, `protocol_version`, `quality_config` | هوية الجلسة وإصدار البروتوكول والعتبات المستعملة |
| `device` | كائن `{model, android}` في بيان الحزمة (يقبل المستورد نصاً قديماً) |
| `finalized` | true بعد اعتماد المستخدم |
| `shots[]` | `file` = `shots/<اسم>` داخل الـ zip (بيان الحزمة؛ والمستورد يقبل الاسم المجرد أيضاً، ADR-41). لكل صورة مقبولة: `step`, `slot`, `file`, `source` (camera/gallery), `camera`, `torch`, `t_ms`, `tier` (A/B), `px_per_mm`, `quality{...}`, `crop[l,t,r,b]` (نسب) |
| `rejected[]` | سجل المرفوضات: `step`, `file`, `source`, `t_ms`, `reasons[]` (unreadable, no_face, eyes_cut, low_res, tilt, gaze, eyes_closed, blur, dark, burnt) |

قواعد للمنصة: `tier=B` أو `source=gallery` لا يُستخدمان للقياس الدقيق قبل قرار؛ لا يُفترض أي معرّف هوية في الحزمة؛ التحليل والقرار كلها من المنصة.
