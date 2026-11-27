// الإعدادات: المظهر، وضع تشغيل تطبيق الهاتف (على الهاتف أو بخادم خارجي)، والمعلومات التقنية للدعم.
import { h, icon, toast } from '../ui.js';
import { api } from '../api.js';
import { ctx, theme } from '../main.js';
import { device, screenScale, frontHfov } from '../device.js';

export default async function (root) {
  const bridge = window.BasirBridge;
  const cur = () => { let t = null; try { t = localStorage.getItem('basir-theme'); } catch {} return t || 'auto'; };
  const seg = h('div', { class: 'seg', role: 'group', 'aria-label': 'المظهر' });
  const paint = () => seg.replaceChildren(...[['auto', 'تلقائي'], ['light', 'فاتح'], ['dark', 'داكن']].map(([k, l]) => h('button', { 'aria-pressed': String(cur() === k), onclick: () => {
    if (k === 'auto') { try { localStorage.removeItem('basir-theme'); } catch {} theme(); } else theme(k); paint();
  } }, l)));
  paint();
  const mode = bridge?.mode?.() || null;
  const appCard = bridge ? h('div', { class: 'card' }, h('h3', {}, 'تطبيق الهاتف'),
    h('p', { class: 'small muted' }, mode === 'local' ? 'تعمل المنصة كاملة داخل هاتفك: التصوير والتحليل والتقرير، ولا يلزم حاسوب ولا إنترنت.' : 'التطبيق متصل بمنصة تعمل على حاسوب في شبكتك.'),
    h('div', { class: 'row' }, h('span', { class: 'chip ' + (mode === 'local' ? 'ok' : 'brand') }, mode === 'local' ? 'يعمل على الهاتف' : 'متصل بخادم خارجي'), h('span', { class: 'chip', dir: 'ltr' }, 'v' + (bridge.version?.() || ''))),
    h('div', { class: 'row', style: 'margin-top:.8rem' },
      mode === 'local' ? h('button', { class: 'btn', onclick: () => bridge.changeServer() }, icon('refresh'), 'الاتصال بخادم خارجي (متقدم)') : h('button', { class: 'btn primary', onclick: () => bridge.useLocal() }, icon('check'), 'العودة للتشغيل على الهاتف'))) : null;
  const tech = h('div', { class: 'body small' }, 'جارٍ التحميل…');
  const d = h('details', { class: 'acc', ontoggle: async () => {
    if (!d.open || tech.dataset.done) return; tech.dataset.done = 1;
    try {
      const hc = await api.health();
      tech.replaceChildren(h('div', { class: 'row' }, hc.checks.map((c) => h('span', { class: 'chip ' + (c.ok ? 'ok' : 'unsure') }, `${c.name}: ${c.ok ? 'جاهز' : 'غير متاح'}`))),
        h('div', { class: 'row small', dir: 'ltr', style: 'justify-content:flex-start;margin-top:.6rem' }, [['شاشة', screenScale() ? Math.round(device().xdpi) + ' dpi' : 'غير معروفة'], ['كاميرا أمامية', frontHfov().deg.toFixed(0) + '° (' + frontHfov().source + ')'], ['جهاز', device()?.model || '—']].map(([k, x]) => h('span', { class: 'chip' }, `${k}: ${x}`))),
        h('div', { class: 'row small', dir: 'ltr', style: 'justify-content:flex-start;margin-top:.6rem' }, Object.entries(ctx.config.versions).map(([k, x]) => h('span', { class: 'chip' }, `${k}: ${x}`))));
      const diagOut = h('pre', { class: 'small', dir: 'ltr', style: 'white-space:pre-wrap;max-height:16rem;overflow:auto;margin-top:.6rem', hidden: true });
      tech.append(h('button', { class: 'btn', style: 'margin-top:.8rem', onclick: async () => {
        try {
          const r = await (await fetch('/api/p/diag')).json();
          diagOut.textContent = 'libs: ' + JSON.stringify(r.libs) + '\n\n[crash]\n' + (r.crash || '-') + '\n\n[log]\n' + (r.log || '-');
          diagOut.hidden = false;
          try { await navigator.clipboard.writeText(diagOut.textContent); toast('نُسخ تقرير الأعطال', false); } catch {}
        } catch (e) { diagOut.textContent = e.message; diagOut.hidden = false; }
      } }, icon('file'), 'عرض ونسخ تقرير الأعطال'), diagOut);
    } catch (e) { tech.textContent = e.message; }
  } }, h('summary', {}, icon('file'), 'معلومات تقنية للدعم'), tech);
  root.append(h('div', { class: 'grid' }, h('h1', {}, 'الإعدادات'),
    h('div', { class: 'card' }, h('h3', {}, 'المظهر'), seg),
    appCard,
    h('div', { class: 'card' }, h('h3', {}, 'الخصوصية'), h('p', { class: 'small muted' }, 'لا تُحفظ أسماء ولا أرقام هوية: رموز مستعارة فقط. الصور والنتائج في هذا الجهاز، ويحذفها الفاحص من صفحة الجلسة.'),
      h('a', { class: 'btn', href: '#/about' }, icon('shield'), 'عن المنصة')),
    d));
}
