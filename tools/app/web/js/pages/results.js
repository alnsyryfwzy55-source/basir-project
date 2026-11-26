// نتائجي: كل جلسات التصوير ونتائج فحوص الشاشة في قائمة واحدة، الأحدث أولاً.
import { h, icon, levelChip, fmtDate, skeleton } from '../ui.js';
import { api } from '../api.js';

const KIND = { va: 'حدة البصر القريبة', farpoint: 'قصر النظر', amsler: 'شبكة أمسلر', color: 'رؤية الألوان' };

export async function allResults(limit = 60) {
  const [sess, tests] = await Promise.all([api.sessions('?limit=' + limit), fetch('/api/p/screen-tests?limit=' + limit, { credentials: 'same-origin' }).then((r) => r.json()).catch(() => [])]);
  const rows = [
    ...sess.filter((s) => s.status === 'done').map((s) => ({ title: 'الجفون والحول', level: s.level, created: s.created, href: '#/session/' + s.id, sub: `${s.n_accepted} صور` })),
    ...tests.map((t) => ({ title: KIND[t.kind] || t.kind, level: t.summary?.overall?.level, created: t.created, sub: t.summary?.overall?.title || '', open: t.summary })),
  ];
  return rows.sort((a, b) => String(b.created).localeCompare(String(a.created)));
}
export async function latestResult() { return (await allResults(10))[0] || null; }

export default async function (root) {
  root.append(skeleton(3));
  const rows = await allResults();
  root.replaceChildren(h('div', { class: 'exam' }, h('h1', { style: 'margin:0' }, 'نتائجي'),
    rows.length ? h('div', { class: 'xlist' }, rows.map((r) => {
      const inner = [h('div', { class: 'xt' }, h('b', {}, r.title), h('span', {}, fmtDate(r.created) + (r.sub ? ' · ' + r.sub : ''))), r.level ? levelChip(r.level) : null];
      return r.href ? h('a', { class: 'xrow', href: r.href }, ...inner) : h('div', { class: 'xrow' }, ...inner);
    })) : h('div', { class: 'isec' }, h('p', { class: 'muted' }, 'لا نتائج بعد. اختر فحصاً من «الفحوص» وستظهر نتيجته هنا.'), h('a', { class: 'bigbtn', style: 'text-decoration:none;margin-top:.8rem', href: '#/' }, 'اختر فحصاً'))));
}
