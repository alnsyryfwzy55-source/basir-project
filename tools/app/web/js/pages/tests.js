import { h, icon, fmtDate, levelChip, skeleton } from '../ui.js';
import { api } from '../api.js';

const KIND = { va: 'حدة البصر', farpoint: 'قصر النظر (النقطة البعيدة)', amsler: 'شبكة أمسلر', color: 'رؤية الألوان' };
export default async function (root, [only] = []) {
  root.append(skeleton(3));
  const [patients, status, rows] = await Promise.all([api.patients(), fetch('/api/p/screen-tests/status').then((r) => r.json()), fetch('/api/p/screen-tests?limit=30').then((r) => r.json())]);
  const shown = only ? rows.filter((r) => r.kind === only) : rows;
  const secure = window.isSecureContext;
  const sel = h('select', { class: 'input', id: 'tp' }, h('option', { value: '' }, 'بدون ربط بمفحوص'), patients.map((p) => h('option', { value: p.id }, `${p.id} · ${p.age_band}`)));
  const go = (path) => { location.href = path + (sel.value ? '?patient=' + encodeURIComponent(sel.value) : ''); };
  const goSpa = (path) => { location.hash = path + (sel.value ? '?patient=' + encodeURIComponent(sel.value) : ''); };
  const card = (title, ic, chips, desc, needs, action, warn) => h('div', { class: 'card' }, h('div', { class: 'row between' }, h('div', { class: 'row', style: 'color:var(--brand)' }, icon(ic), h('h2', { style: 'margin:0;color:var(--text)' }, title))),
    h('p', { class: 'muted' }, desc), h('div', { class: 'row', style: 'margin-bottom:.6rem' }, chips.map((c) => h('span', { class: 'chip' }, c))),
    h('ul', { class: 'small', style: 'padding-inline-start:1.2rem;margin:0 0 1rem' }, needs.map((n) => h('li', {}, n))), warn || null, action);
  root.replaceChildren(h('div', { class: 'grid' },
    h('div', {}, h('h1', {}, only ? ({ va: 'حدة البصر', farpoint: 'قصر النظر', amsler: 'شبكة أمسلر', color: 'رؤية الألوان' })[only] : 'اختبارات الشاشة'), h('p', { class: 'muted', style: 'max-width:70ch' }, 'اختبار يُجرى على شاشة اللابتوب لا على الهاتف. تُحفظ النتيجة مع رمز المفحوص إن اخترته، وتظهر أدناه.')),
    h('div', { class: 'card flat' }, h('div', { class: 'field', style: 'margin:0;max-width:420px' }, h('label', { for: 'tp' }, 'ربط النتيجة بمفحوص'), sel)),
    h('div', { class: only ? 'grid' : 'grid g2' },
      ...[card('حدة البصر', 'eye', ['حلقات لانداولت C', 'عين بعين', 'بلا بطاقة ولا شريط', '≈ 5 دقائق'], 'يقرأ المفحوص اتجاه فتحة الحلقة وهي تصغر تدريجياً، ويقدّر النظام حدة البصر (logMAR) بفاصل ثقة.',
        ['كرسي على بعد نحو 1.5 م من الشاشة (بلا شريط قياس)', 'حجم الشاشة يُقرأ تلقائياً، وإلا تكتب قطرها بالبوصة مرة واحدة', 'غطاء للعين الأخرى بالكف دون ضغط'],
        h('button', { class: 'btn primary lg', onclick: () => go('/va') }, 'بدء اختبار حدة البصر')),
      card('قصر النظر', 'activity', ['كاميرا الحاسوب الأمامية', 'بلا شريط قياس', '≈ 3 دقائق'], 'تقيس الكاميرا بُعدك عن الشاشة تلقائياً بينما تبتعد حتى يبدأ الحرف بالغموض، وتُقدَّر النقطة البعيدة وقصر النظر التقريبي.',
        ['اخلع النظارة وانظر إلى الحلقة', 'مكان مضيء ووجه ظاهر للكاميرا'],
        h('button', { class: 'btn primary lg', disabled: !status.farpoint_ready || !secure, onclick: () => go('/farpoint') }, 'بدء اختبار قصر النظر'),
        !status.farpoint_ready ? h('div', { class: 'alert info', style: 'margin-bottom:1rem' }, icon('info'), h('div', {}, h('p', {}, 'يحتاج هذا الاختبار تنزيل مكتبة الوجه مرة واحدة (يلزم إنترنت):'), h('code', { dir: 'ltr' }, 'python -m tools.fetch_mediapipe'))) : !secure ? h('div', { class: 'alert info', style: 'margin-bottom:1rem' }, icon('info'), h('p', {}, 'تحتاج الكاميرا اتصالاً آمناً: افتح المنصة بـ https أو من الحاسوب نفسه.')) : null),
      card('شبكة أمسلر', 'file', ['عين بعين', 'على بعد 30 سم', '≈ 3 دقائق'], 'شبكة من مربعات صغيرة تكشف تشوهاً أو بقعة غائبة في مركز الرؤية، وتُستعمل لمتابعة البقعة الصفراء (الشبكية المركزية).',
        ['شاشة بحجم معروف: يُقرأ تلقائياً أو تكتب قطرها بالبوصة', 'نظارة القراءة إن كنت تستعملها', 'تغطية العين الأخرى بالكف دون ضغط'],
        h('button', { class: 'btn primary lg', onclick: () => goSpa('#/amsler') }, 'بدء شبكة أمسلر')),
      card('رؤية الألوان', 'eye', ['الأحمر والأخضر', '9 لوحات', '≈ 2 دقيقتان'], 'لوحات من نقاط ملونة يختبئ فيها رقم، يقرؤه من يميّز الأحمر والأخضر ويصعب على من يعاني ضعفاً في إدراكهما.',
        ['سطوع الشاشة بأعلى مستوى', 'تعطيل مرشح الضوء الأزرق ووضع الليل', 'النظارة المعتادة وإضاءة غرفة عادية'],
        h('button', { class: 'btn primary lg', onclick: () => goSpa('#/color') }, 'بدء اختبار الألوان'))].filter((_, i) => !only || ['va', 'farpoint', 'amsler', 'color'][i] === only)),
    h('div', { class: 'card' }, h('h3', {}, 'آخر النتائج'),
      shown.length ? h('div', { class: 'tablewrap' }, h('table', { class: 't' }, h('thead', {}, h('tr', {}, ['الاختبار', 'المفحوص', 'الوقت', 'النتيجة', 'التفصيل'].map((x) => h('th', {}, x)))),
        h('tbody', {}, shown.map((r) => h('tr', {}, h('td', {}, KIND[r.kind] || r.kind), h('td', {}, r.patient_id), h('td', {}, fmtDate(r.created)), h('td', {}, levelChip(r.summary.overall.level)), h('td', { class: 'small' }, r.summary.overall.title)))))) : h('p', { class: 'muted' }, 'لا نتائج محفوظة بعد.'))));
}
