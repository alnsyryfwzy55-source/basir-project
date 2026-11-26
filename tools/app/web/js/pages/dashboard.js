// الرئيسية: اختر فحصاً (قائمة عمودية بأزرار كبيرة) وآخر نتيجة. بلا إحصاءات ولا مصطلحات فاحص.
import { h, icon, levelChip, fmtDate, skeleton } from '../ui.js';
import { api } from '../api.js';
import { EXAMS } from '../exams.js';
import { ctx } from '../main.js';
import { latestResult } from './results.js';

export default async function (root) {
  root.append(skeleton(3));
  const last = await latestResult().catch(() => null);
  const EV = ctx.config.evidence || {};
  const evOf = (k) => ({ amsler: 'amsler', color: 'color', va: 'va', farpoint: 'farpoint', photo: 'ptosis' }[k]);
  root.replaceChildren(h('div', { class: 'exam' },
    h('div', {}, h('h1', { style: 'margin:0' }, 'اختر فحصاً'), h('p', { class: 'muted', style: 'margin:.2rem 0 0' }, 'كل فحص يحدد لك ما يكشفه وكم يستغرق قبل أن تبدأ.')),
    h('div', { class: 'xlist' }, EXAMS.map((x) => h('a', { class: 'xrow', href: x.href },
      h('div', { class: 'xi' }, icon(x.icon)), h('div', { class: 'xt' }, h('b', {}, x.title), h('span', {}, x.short), EV[evOf(x.key)] ? h('span', { class: 'chip', style: 'margin-top:.25rem' }, EV[evOf(x.key)].label_ar) : null),
      h('div', { class: 'xm' }, x.mins, icon('chevron'))))),
    last ? h('a', { class: 'isec', href: last.href, style: 'text-decoration:none;color:inherit' }, h('h3', {}, 'آخر نتيجة'), h('div', { class: 'row between' }, h('b', {}, last.title), levelChip(last.level)), h('div', { class: 'small muted' }, fmtDate(last.created))) : null));
}
