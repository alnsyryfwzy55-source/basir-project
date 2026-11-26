import { h, icon } from '../ui.js';
import { CONDITIONS, URGENT, PREVENTION, CHECKUPS, PARENTS, SOURCES } from './learn-data.js';

const COV = { platform: ['brand', 'تساعد المنصة في فحصه'] };
export default function (root, [open]) {
  let q = '', f = 'all';
  const acc = h('div', {});
  const draw = () => {
    const xs = CONDITIONS.filter((c) => (f === 'all' || (f === 'kids' && /الأطفال|الجميع/.test(c.who)) || (f === 'adults' && /البالغون|الجميع|بعد|كبار|السكري|الشمس/.test(c.who)) || (f === 'platform' && c.coverage === 'platform'))
      && (!q || (c.title + c.what + c.signs.join(' ')).includes(q)));
    acc.replaceChildren(...(xs.length ? xs.map(cond) : [h('p', { class: 'muted' }, 'لا نتائج مطابقة.')]));
  };
  const cond = (c) => {
    const cov = COV[c.coverage];
    const col = (t, a) => h('div', {}, h('h4', {}, t), h('ul', {}, a.map((x) => h('li', {}, x))));
    return h('details', { class: 'acc', id: 'c-' + c.id, open: open === c.id }, h('summary', {}, icon(c.icon), c.title, cov ? h('span', { class: 'chip ' + cov[0], style: 'margin-inline-start:.4rem' }, cov[1]) : null),
      h('div', { class: 'body' }, h('p', {}, c.what), h('p', { class: 'small muted' }, h('b', {}, 'الفئة: '), c.who, c.covText ? [' · ', h('b', {}, 'دور المنصة: '), c.covText] : null),
        h('div', { class: 'cols' }, col('علامات الانتباه', c.signs), col('الوقاية', c.prevent), col('متى تراجع الطبيب', c.doctor)), c.link ? h('div', { style: 'margin-top:.8rem' }, h('a', { class: 'btn primary', href: c.link[0] }, c.link[1])) : null));
  };
  const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'تصفية' }, [['all', 'الكل'], ['kids', 'الأطفال'], ['adults', 'البالغون'], ['platform', 'ما تقيسه المنصة']].map(([k, l]) =>
    h('button', { 'aria-pressed': String(k === f), onclick: (e) => { f = k; seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget))); draw(); } }, l)));
  root.append(h('div', { class: 'grid' },
    h('div', {}, h('h1', {}, 'التوعية والوقاية'), h('p', { class: 'muted', style: 'max-width:70ch' }, 'معلومات عامة لحماية البصر والانتباه للعلامات المبكرة. لا تغني عن فحص الطبيب، ولا تصلح للتشخيص الذاتي.')),
    h('div', { class: 'alert err' }, icon('alert'), h('div', {}, h('h3', { style: 'margin:0 0 .3rem' }, 'توجّه للطوارئ فوراً إذا حدث'), h('ul', { style: 'margin:0;padding-inline-start:1.2rem' }, URGENT.map((u) => h('li', {}, u))))),
    h('div', { class: 'row between' }, seg, h('input', { class: 'input', id: 'lq', placeholder: 'ابحث في الأمراض والأعراض', 'aria-label': 'بحث', style: 'max-width:320px', oninput: (e) => { q = e.target.value.trim(); draw(); } })),
    h('section', {}, h('h2', {}, 'الأمراض والحالات الشائعة'), acc),
    h('section', {}, h('h2', {}, 'الوقاية في الحياة اليومية'), h('div', { class: 'grid g3' }, PREVENTION.map(([t, d, ic]) => h('div', { class: 'card flat' }, h('div', { class: 'row', style: 'color:var(--brand)' }, icon(ic), h('h3', { style: 'margin:0;color:var(--text)' }, t)), h('p', { class: 'small muted', style: 'margin:.5rem 0 0' }, d))))),
    h('section', {}, h('h2', {}, 'الفحص الدوري: متى؟'), h('div', { class: 'card tablewrap' }, h('table', { class: 't' }, h('tbody', {}, CHECKUPS.map(([a, b]) => h('tr', {}, h('th', { style: 'white-space:nowrap' }, a), h('td', {}, b))))))),
    h('section', {}, h('h2', {}, 'للأهل: علامات عند الأطفال'), h('div', { class: 'card' }, h('ul', { style: 'margin:0;padding-inline-start:1.2rem' }, PARENTS.map((p) => h('li', {}, p))), h('p', { class: 'small muted', style: 'margin:.8rem 0 0' }, 'الأطفال لا يشتكون غالباً لأنهم يظنون أن ما يرونه طبيعي. الفحص المبكر أهم من انتظار الشكوى.'))),
    h('section', { class: 'card flat' }, h('h3', {}, 'مصادر للاستزادة'), h('div', { class: 'row' }, SOURCES.map(([t, u]) => h('a', { class: 'chip brand', href: u, target: '_blank', rel: 'noopener noreferrer' }, t))))));
  draw();
  if (open) setTimeout(() => document.getElementById('c-' + open)?.scrollIntoView({ block: 'start' }), 50);
}
