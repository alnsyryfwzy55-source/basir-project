// مكوّنات الفحوص الذاتية (ADR-47): تعريف الفحص ثم النتيجة بنص واحد مفهوم وإجراء واحد. بلا مصطلحات ولا إدخال نصي.
import { h, icon, LEVEL } from './ui.js';
import { ctx } from './main.js';

export const head = (title, back = '#/') => h('div', { class: 'xhead' }, h('a', { class: 'back', href: back, 'aria-label': 'رجوع' }, icon('chevron')), h('h1', {}, title));
export const progress = (p) => h('div', { class: 'xprog', role: 'progressbar', 'aria-valuenow': String(Math.round(p * 100)) }, h('i', { style: `width:${Math.round(p * 100)}%` }));

/** شاشة التعريف: ما هذا الفحص؟ ماذا ستحصل عليه؟ ماذا تحتاج؟ ثم زر واحد كبير. */
export function intro({ ic, title, what, gets, needs = [], minutes, note, extra, startLabel = 'ابدأ الفحص', onStart, back = '#/' }) {
  const sec = (t, body) => h('div', { class: 'isec' }, h('h3', {}, t), body);
  const btn = h('button', { class: 'bigbtn', onclick: () => onStart(btn) }, icon('chevron'), startLabel);
  return h('div', { class: 'exam' }, head(title, back), h('div', { style: 'text-align:center' }, h('div', { class: 'hero-ic' }, icon(ic)), minutes ? h('span', { class: 'chip' }, icon('clock'), minutes) : null),
    sec('ما هذا الفحص؟', h('p', {}, what)), sec('ماذا ستحصل عليه؟', h('p', {}, gets)),
    needs.length ? sec('ماذا تحتاج؟', h('ul', {}, needs.map((n) => h('li', {}, n)))) : null,
    extra || null, note ? h('p', { class: 'small muted', style: 'margin:0' }, note) : null, h('div', { class: 'cta' }, btn));
}

const ADVICE = { ok: 'لا يلزم إجراء الآن. كرّر الفحص دورياً أو إن تغيّرت رؤيتك.', unsure: 'أعد الفحص بالشروط المذكورة. إن تكررت النتيجة فاستشر طبيب العيون.', refer: 'يُنصح بمراجعة طبيب العيون. وإن ظهر ذلك فجأة أو مع ألم أو وميض فبأقرب وقت.' };

/** شاشة النتيجة: العنوان، المعنى، «ماذا أفعل الآن؟»، مستوى الدليل. */
export function result({ level, title, message, items = [], evidenceKey, again, back = '#/' }) {
  const ev = evidenceKey ? ctx.config?.evidence?.[evidenceKey] : null;
  return h('div', { class: 'exam' }, head('النتيجة', back),
    h('div', { class: 'reslt lv-' + level }, h('div', { class: 'big' }, icon(LEVEL[level].icon)), h('div', {}, h('h2', {}, title), h('p', {}, message))),
    items.length ? h('div', { class: 'isec' }, items.map((i) => h('div', { style: 'margin:.35rem 0' }, h('b', {}, i.title), h('div', { class: 'small' }, i.message)))) : null,
    h('div', { class: 'nextbox' }, h('b', {}, 'ماذا أفعل الآن؟'), h('div', { class: 'small' }, ADVICE[level] || ADVICE.unsure)),
    ev ? h('div', { class: 'row tiny' }, h('span', { class: 'chip', title: 'مستوى الدليل لهذا الفحص' }, ev.label_ar), h('span', { class: 'muted' }, 'النتيجة تقريبية')) : null,
    h('div', { class: 'cta' }, again ? h('button', { class: 'bigbtn sec', onclick: again }, icon('refresh'), 'أعد الفحص') : null, h('a', { class: 'bigbtn', style: 'text-decoration:none;margin-top:.6rem', href: back }, 'العودة للفحوص')));
}

/** رسالة «يعمل داخل التطبيق» لفحص يحتاج حساسات الجهاز. */
export const needsApp = (title) => h('div', { class: 'exam' }, head(title), h('div', { class: 'alert warn' }, icon('info'), h('p', {}, 'هذا الفحص يحتاج قياسات الجهاز (حجم الشاشة وزاوية الكاميرا)، ويعمل داخل تطبيق بصير على الهاتف.')));
