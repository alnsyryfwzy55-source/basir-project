// أدوات الواجهة: بناء عناصر آمن (بلا innerHTML للنصوص القادمة من الخادم)، أيقونات، إشعارات، نوافذ.
const ICONS = {
  home: ['M3 11l9-8 9 8v10a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z'],
  camera: ['M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z', 'C12,13,4'],
  plus: ['M12 5v14M5 12h14'], list: ['M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01'],
  upload: ['M12 16V4M7 9l5-5 5 5M4 20h16'],
  book: ['M4 5a2 2 0 0 1 2-2h13v15H6a2 2 0 0 0-2 2zM4 20a2 2 0 0 1 2-2h13v3H6a2 2 0 0 1-2-1'],
  shield: ['M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z', 'M9 12l2 2 4-4'],
  eye: ['M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z', 'C12,12,3'],
  check: ['M5 12l5 5 9-10'], alert: ['M12 3l10 18H2z', 'M12 10v5M12 18h.01'],
  help: ['C12,12,9', 'M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.7.4-1 1-1 1.7M12 17h.01'],
  x: ['M6 6l12 12M18 6L6 18'], trash: ['M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3'],
  print: ['M7 8V3h10v5M7 17H4v-7h16v7h-3M7 14h10v7H7z'],
  moon: ['M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z'],
  sun: ['C12,12,4', 'M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M5 19l1.5-1.5M17.5 6.5L19 5'],
  zap: ['M13 2L4 14h7l-1 8 9-12h-7z'], lock: ['M5 11h14v10H5z', 'M8 11V8a4 4 0 0 1 8 0v3'],
  refresh: ['M20 11a8 8 0 0 0-14.5-4M4 4v4h4M4 13a8 8 0 0 0 14.5 4M20 20v-4h-4'],
  user: ['C12,8,4', 'M4 21c0-4 4-6 8-6s8 2 8 6'], search: ['C11,11,7', 'M20 20l-4-4'],
  chevron: ['M15 6l-6 6 6 6'], info: ['C12,12,9', 'M12 11v5M12 8h.01'],
  image: ['M3 5h18v14H3z', 'M3 16l5-5 4 4 3-3 6 6'], clock: ['C12,12,9', 'M12 7v5l3 2'],
  heart: ['M12 21s-8-5-8-11a4.5 4.5 0 0 1 8-2.5A4.5 4.5 0 0 1 20 10c0 6-8 11-8 11z'],
  activity: ['M3 12h4l3-8 4 16 3-8h4'], file: ['M6 3h8l4 4v14H6z', 'M14 3v4h4'],
  palette: ['C8,9,1.2', 'C12,6.5,1.2', 'C16,9,1.2', 'M12 3a9 9 0 1 0 0 18c1.5 0 2-1 1.5-2-.6-1.3.2-2.5 1.7-2.5H18a3 3 0 0 0 3-3A9 9 0 0 0 12 3z'],
  settings: ['C12,12,3', 'M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1L7 17M17 7l2.1-2.1'],
  grid: ['M3 3h18v18H3z', 'M9 3v18M15 3v18M3 9h18M3 15h18'], menu: ['M4 6h16M4 12h16M4 18h16'],
  logout: ['M10 4H5v16h5M15 8l4 4-4 4M19 12H9'], volume: ['M4 10v4h4l5 4V6L8 10z', 'M16 9a4 4 0 0 1 0 6'],
};
const NS = 'http://www.w3.org/2000/svg';
export function icon(name, cls = '') {
  const s = document.createElementNS(NS, 'svg');
  s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'icon ' + cls); s.setAttribute('aria-hidden', 'true');
  for (const d of ICONS[name] || []) {
    if (d.startsWith('C')) { const [cx, cy, r] = d.slice(1).split(',').map(Number); const c = document.createElementNS(NS, 'circle'); c.setAttribute('cx', cx); c.setAttribute('cy', cy); c.setAttribute('r', r); s.append(c); }
    else { const p = document.createElementNS(NS, 'path'); p.setAttribute('d', d); s.append(p); }
  }
  return s;
}
export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k === 'class') el.className = v;
    else if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'dataset') Object.assign(el.dataset, v);
    else if (k in el && k !== 'list') { try { el[k] = v; } catch { el.setAttribute(k, v); } }
    else el.setAttribute(k, v === true ? '' : v);
  }
  const add = (c) => { if (c == null || c === false) return; if (Array.isArray(c)) c.forEach(add); else el.append(c.nodeType ? c : document.createTextNode(String(c))); };
  kids.forEach(add);
  return el;
}
export const LEVEL = {
  ok: { label: 'لا مؤشر ظاهر', short: 'لا مؤشر', icon: 'check' },
  refer: { label: 'يُنصح بمراجعة الطبيب', short: 'إحالة', icon: 'alert' },
  unsure: { label: 'غير حاسم', short: 'غير حاسم', icon: 'help' },
};
export const levelChip = (lv) => h('span', { class: 'chip ' + (lv || '') }, icon(LEVEL[lv]?.icon || 'clock'), LEVEL[lv]?.short || 'قيد المعالجة');
export function toast(msg, err = false) {
  const t = h('div', { class: 'toast' + (err ? ' err' : ''), role: 'status' }, msg);
  document.getElementById('toasts').append(t); setTimeout(() => t.remove(), err ? 5200 : 3000);
}
export function modal(content, { wide = false, className = '' } = {}) {
  const bg = h('div', { class: 'modal-bg ' + className, onclick: (e) => e.target === bg && close() });
  const box = h('div', { class: 'modal', role: 'dialog', 'aria-modal': 'true' }, content);
  bg.append(box); document.body.append(bg);
  const key = (e) => e.key === 'Escape' && close();
  document.addEventListener('keydown', key);
  function close() { bg.remove(); document.removeEventListener('keydown', key); }
  return { close, box };
}
export function confirmBox(title, text, okLabel = 'تأكيد') {
  return new Promise((res) => {
    const m = modal([h('h3', {}, title), h('p', { class: 'muted' }, text),
      h('div', { class: 'row', style: 'justify-content:flex-end' },
        h('button', { class: 'btn', onclick: () => { m.close(); res(false); } }, 'إلغاء'),
        h('button', { class: 'btn danger', onclick: () => { m.close(); res(true); } }, okLabel))]);
  });
}
export function lightbox(src) { const m = modal(h('img', { src, alt: 'صورة مكبّرة', onclick: () => m.close() }), { className: 'lightbox' }); m.box.style.cssText = 'background:none;box-shadow:none;padding:0;max-width:none;width:auto'; }
const AR = new Intl.NumberFormat('ar-EG-u-nu-latn');
export const num = (n) => AR.format(n);
export function fmtDate(ts) { const d = new Date(ts * 1000); return d.toLocaleDateString('ar', { day: 'numeric', month: 'short', year: 'numeric' }) + ' ' + d.toLocaleTimeString('ar', { hour: '2-digit', minute: '2-digit' }); }
export const skeleton = (n = 3) => h('div', { class: 'grid' }, Array.from({ length: n }, () => h('div', { class: 'skel', style: 'height:64px' })));

// شارة مستوى الدليل + اتساق القياس بين صور الجلسة (ADR-44): نتائج تقريبية، والاتساق ليس دقة
const CONS = { high: ['عالٍ', 'ok'], medium: ['متوسط', 'unsure'], low: ['منخفض', 'refer'] };
export function evidenceLine(ev) {
  if (!ev) return null;
  const c = ev.consistency, cl = c && CONS[c.level];
  return h('div', { class: 'row tiny', style: 'gap:.4rem;margin-top:.3rem' }, h('span', { class: 'chip', title: 'مستوى الدليل لهذا الفحص' }, ev.label_ar),
    cl ? h('span', { class: 'chip ' + cl[1], title: 'تشتت القياس بين صور الجلسة الصالحة، وليس مقياساً للدقة' }, `اتساق الصور: ${cl[0]}`, c.sd != null ? ` (±${c.sd} ${c.unit_ar})` : '') : null);
}
