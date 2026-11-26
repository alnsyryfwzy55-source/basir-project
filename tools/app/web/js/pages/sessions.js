import { h, icon, skeleton } from '../ui.js';
import { api } from '../api.js';
import { sessionRow } from './dashboard.js';

export default async function (root) {
  root.append(skeleton(5));
  const all = await api.sessions('?limit=500');
  let f = 'all', q = '';
  const list = h('div', { class: 'list' });
  const draw = () => {
    const xs = all.filter((s) => (f === 'all' || s.level === f || (f === 'open' && s.status !== 'done')) && (!q || (s.patient_id + s.id).toLowerCase().includes(q)));
    list.replaceChildren(...(xs.length ? xs.map(sessionRow) : [h('p', { class: 'muted', style: 'padding:1rem' }, all.length ? 'لا نتائج مطابقة.' : 'لا جلسات بعد.')]));
  };
  const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'تصفية' }, [['all', 'الكل'], ['refer', 'إحالة'], ['unsure', 'غير حاسم'], ['ok', 'لا مؤشر'], ['open', 'غير مكتملة']].map(([k, l]) =>
    h('button', { 'aria-pressed': String(k === f), onclick: (e) => { f = k; seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', String(b === e.currentTarget))); draw(); } }, l)));
  const s = h('input', { class: 'input', id: 'q', placeholder: 'بحث برمز المفحوص أو الجلسة', 'aria-label': 'بحث', style: 'max-width:340px', oninput: (e) => { q = e.target.value.trim().toLowerCase(); draw(); } });
  root.replaceChildren(h('div', { class: 'grid' }, h('div', { class: 'row between' }, h('h1', {}, 'الجلسات'), h('a', { class: 'btn primary', href: '#/new' }, icon('plus'), 'فحص جديد')), h('div', { class: 'row' }, seg, s), h('div', { class: 'card' }, list)));
  draw();
}
