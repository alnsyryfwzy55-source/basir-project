// تقرير الجلسة للطباعة وحفظ PDF (FR-18): كل قيمة بسببها، عدد الصور المستعملة، الصورة الممثلة، الإصدارات، رأي الفاحص وخانة توقيع.
import { h, icon, fmtDate, LEVEL, skeleton } from '../ui.js';
import { api, fileUrl } from '../api.js';
import { ctx } from '../main.js';
import { BRAND } from '../brand.js';
import { mrdChart, devChart } from '../charts.js';

const FINAL = { ok: 'لا مؤشر', refer: 'إحالة', unsure: 'غير حاسم' };
const REV = { agree: 'يتفق مع نتيجة النظام', disagree: 'يخالف نتيجة النظام' };

export default async function (root, [sid]) {
  root.append(skeleton(3));
  const s = await api.session(sid), r = s.result;
  if (!r) { root.replaceChildren(h('div', { class: 'alert warn' }, icon('info'), h('p', {}, 'لا تقرير قبل اكتمال التحليل.'), h('a', { class: 'btn', href: '#/session/' + sid }, 'عودة'))); return; }
  const lv = r.overall.level, rep = r.representative_shot;
  const reasons = (ctx.config.reasons_ar), t = (k, v) => h('tr', {}, h('th', {}, k), h('td', {}, v));
  const doc = h('article', { class: 'paper', 'aria-label': 'تقرير الجلسة' },
    h('header', { class: 'paper-head' },
      h('div', { class: 'row', style: 'flex-wrap:nowrap' }, h('img', { src: '/static/icon.svg', alt: '', width: 44, height: 44 }), h('div', {}, h('div', { class: 'paper-brand' }, BRAND.name), h('div', { class: 'small muted' }, 'تقرير فحص أولي للعينين'))),
      h('div', { class: 'small', style: 'text-align:end' }, h('div', {}, fmtDate(s.created)), h('div', { dir: 'ltr' }, s.id))),
    h('table', { class: 'kv' }, h('tbody', {}, t('المفحوص (رمز مستعار)', s.patient_id + (s.patient ? ` · الفئة العمرية ${s.patient.age_band}` : '')),
      t('عدد الصور', `${r.n_valid} دخلت القرار من أصل ${r.n_total}`), t('مصدر الجلسة', s.source === 'package' ? 'حزمة مستوردة' : 'كاميرا المنصة'))),
    h('div', { class: 'result lv-' + lv + ' avoid' }, h('div', { class: 'big' }, icon(LEVEL[lv].icon)), h('div', {}, h('h2', {}, r.overall.title), h('p', {}, r.overall.message))),
    h('h3', {}, 'نتائج الفحوص'),
    h('table', { class: 't avoid' }, h('thead', {}, h('tr', {}, ['الفحص', 'القيمة', 'القرار', 'التوضيح', 'السبب التقني'].map((x) => h('th', {}, x)))),
      h('tbody', {}, r.items.length ? r.items.map((i) => h('tr', {}, h('td', {}, h('b', {}, i.title)), h('td', {}, i.value || '—'), h('td', {}, h('span', { class: 'chip ' + i.level }, LEVEL[i.level].short)), h('td', {}, i.message, i.evidence ? h('div', { class: 'tiny' }, `${i.evidence.label_ar}` + (i.evidence.consistency?.sd != null ? ` · اتساق الصور ±${i.evidence.consistency.sd} ${i.evidence.consistency.unit_ar}` : '')) : null), h('td', { dir: 'ltr', class: 'tiny' }, (i.details?.reasons || []).join('; ') || '—')))
        : [h('tr', {}, h('td', { colspan: 5 }, 'لا قياسات: عدد الصور الصالحة غير كافٍ.'))])),
    r.notes.length ? h('p', { class: 'small' }, h('b', {}, 'ملاحظات: '), r.notes.join(' ')) : null,
    rep ? h('figure', { class: 'avoid' }, h('img', { src: fileUrl(sid, 'overlay', rep), alt: 'الصورة الممثلة مع رسوم القياس', class: 'overlayimg', style: 'max-height:75mm;width:auto;max-width:100%;margin:0 auto' }), h('figcaption', { class: 'tiny muted' }, 'الصورة الممثلة: حدود القزحية (أخضر)، انعكاس الفلاش (أحمر)، ارتفاع الجفن (أصفر).')) : null,
    (r.visuals && (r.visuals.crop_od || r.visuals.crop_os)) ? h('div', { class: 'eyecrops avoid' }, [['crop_od', 'العين اليمنى'], ['crop_os', 'العين اليسرى']].filter(([k]) => r.visuals[k]).map(([k, l]) => h('figure', {}, h('img', { src: fileUrl(sid, k, rep), alt: l }), h('figcaption', {}, l)))) : null,
    r.series?.length ? h('div', { class: 'grid g2 avoid', style: 'margin-top:.8rem' }, h('div', {}, h('h3', {}, 'ارتفاع الجفن لكل صورة'), mrdChart(r.series, r.thresholds || {})), h('div', {}, h('h3', {}, 'انحراف العينين'), devChart(r.series, r.thresholds || {}))) : null,
    h('h3', {}, 'الصور'),
    h('table', { class: 't avoid' }, h('thead', {}, h('tr', {}, ['#', 'الحالة', 'الدقة (بكسل/ملم)', 'المصدر', 'السبب'].map((x) => h('th', {}, x)))),
      h('tbody', {}, s.shots.map((x) => h('tr', {}, h('td', {}, x.id), h('td', {}, x.accepted ? (x.eligible ? 'دخلت القرار' : 'أرشيف') : 'مرفوضة'), h('td', {}, x.metrics.px_per_mm ? x.metrics.px_per_mm.toFixed(1) : '—'), h('td', {}, x.source), h('td', {}, x.reasons.map((k) => reasons[k] || k).join('، ') || '—'))))),
    h('h3', {}, 'مراجعة الفاحص'),
    h('table', { class: 'kv avoid' }, h('tbody', {}, s.review ? [t('الرأي', REV[s.review.verdict]), s.review.final ? t('التقدير النهائي', FINAL[s.review.final]) : null, s.review.note ? t('ملاحظة', s.review.note) : null, s.review.examiner ? t('الفاحص', s.review.examiner) : null]
      : [t('الرأي', 'لم تُسجَّل مراجعة بعد')]), ),
    h('div', { class: 'sign avoid' }, h('div', {}, 'اسم الفاحص: ........................................'), h('div', {}, 'التوقيع والتاريخ: ........................................')),
    h('footer', { class: 'paper-foot avoid' },
      h('p', { class: 'small', style: 'font-weight:700' }, r.disclaimer),
      h('p', { class: 'tiny muted' }, r.scale_note),
      h('div', { class: 'tiny muted', dir: 'ltr', style: 'text-align:left' }, Object.entries(r.versions).map(([k, v]) => `${k}: ${v}`).join(' · '))));
  root.replaceChildren(h('div', { class: 'grid' },
    h('div', { class: 'row between noprint' }, h('a', { class: 'btn', href: '#/session/' + sid }, icon('chevron'), 'عودة للجلسة'),
      h('div', { class: 'row' }, h('span', { class: 'small muted' }, 'في نافذة الطباعة اختر «حفظ كـ PDF»'), h('button', { class: 'btn primary', onclick: () => print() }, icon('print'), 'حفظ PDF / طباعة'))), doc));
}
