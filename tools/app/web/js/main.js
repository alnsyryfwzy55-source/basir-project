import { h, icon, toast } from './ui.js';
import { api, setAuthHandler } from './api.js';
import { BRAND } from './brand.js';

import { EXAMS } from './exams.js';

// التنقل (ADR-47): أربعة تبويبات للهاتف؛ الشريط الجانبي (للشاشات العريضة) يضيف قائمة الفحوص. ميزات الفاحص (المفحوصون، الاستيراد، التدقيق) خارج التنقل.
const NAV_GROUPS = [
  ['الفحوص', [['#/', 'home', 'كل الفحوص'], ...EXAMS.map((e) => [e.href, e.icon, e.title, e.short])]],
  [null, [['#/results', 'list', 'نتائجي'], ['#/learn', 'book', 'تعلّم'], ['#/settings', 'settings', 'الإعدادات']]],
];
const NAV = NAV_GROUPS.flatMap(([, items]) => items);
const TABS = [['#/', 'home', 'الفحوص'], ['#/results', 'list', 'نتائجي'], ['#/learn', 'book', 'تعلّم'], ['#/settings', 'settings', 'الإعدادات']];
const TESTS = { va: () => import('./pages/va.js'), farpoint: () => import('./pages/farpoint.js'), amsler: () => import('./pages/amsler.js'), color: () => import('./pages/color.js') };
const ROUTES = [
  [/^#?\/?$/, () => import('./pages/dashboard.js')], [/^#\/welcome$/, () => import('./pages/welcome.js')], [/^#\/new$/, () => import('./pages/newsession.js')],
  [/^#\/(?:results|sessions)$/, () => import('./pages/results.js')],
  [/^#\/session\/(S-[0-9a-f]{16})$/, () => import('./pages/session.js')], [/^#\/report\/(S-[0-9a-f]{16})$/, () => import('./pages/report.js')],
  [/^#\/(?:tests\/)?(va)(?:\?.*)?$/, TESTS.va], [/^#\/(?:tests\/)?(farpoint)(?:\?.*)?$/, TESTS.farpoint], [/^#\/(?:tests\/)?(amsler)(?:\?.*)?$/, TESTS.amsler], [/^#\/(?:tests\/)?(color)(?:\?.*)?$/, TESTS.color],
  [/^#\/import$/, () => import('./pages/importer.js')],
  [/^#\/learn(?:\/([\w-]+))?$/, () => import('./pages/learn.js')], [/^#\/(?:about|trust)$/, () => import('./pages/about.js')], [/^#\/settings$/, () => import('./pages/settings.js')],
];
export const ctx = { config: null, state: null, profile: null };
let cleanup = null, token = 0;

export function theme(set) {
  try { if (set) localStorage.setItem('basir-theme', set); } catch {}
  let t = null; try { t = localStorage.getItem('basir-theme'); } catch {}
  if (t) document.documentElement.dataset.theme = t; else delete document.documentElement.dataset.theme;
  document.querySelector('meta[name=theme-color]')?.setAttribute('content', getComputedStyle(document.documentElement).getPropertyValue('--bg') || '#0b1424');
}
const isDark = () => document.documentElement.dataset.theme === 'dark' || (!document.documentElement.dataset.theme && matchMedia('(prefers-color-scheme: dark)').matches);

function chrome() {
  const side = document.getElementById('side');
  side.replaceChildren(
    h('div', { class: 'brand' }, h('img', { class: 'mark', src: '/static/icon.svg', alt: '' }), h('div', {}, BRAND.name, h('small', {}, BRAND.tagline))),
    h('nav', { class: 'nav' }, NAV_GROUPS.map(([title, items]) => h('div', { class: 'ngroup' }, title ? h('div', { class: 'ntitle' }, title) : null,
      items.map(([href, ic, label, sub]) => h('a', { href, dataset: { href } }, icon(ic), h('span', {}, label, sub ? h('small', {}, sub) : null)))))),
    h('div', { class: 'spacer' }),
    ...(ctx.state?.auth_required ? [h('a', { class: 'btn', href: '#', onclick: (e) => { e.preventDefault(); document.cookie = 'basir_auth=; Max-Age=0; Path=/'; location.reload(); } }, icon('logout'), 'خروج')] : []),
    h('div', { class: 'tiny muted', style: 'padding:.6rem' }, ctx.config ? `الإصدار ${ctx.config.versions.code}` : ''));
  document.getElementById('tabbar').replaceChildren(...TABS.map(([href, ic, label]) => h('a', { href, dataset: { href } }, icon(ic), label)));
  const top = document.getElementById('top');
  const tb = h('button', { class: 'btn', 'aria-label': 'تبديل المظهر', onclick: () => { theme(isDark() ? 'light' : 'dark'); tb.replaceChildren(icon(isDark() ? 'sun' : 'moon')); } }, icon(isDark() ? 'sun' : 'moon'));
  top.replaceChildren(h('div', { class: 'where', id: 'where' }), tb);
}
function mark(hash) {
  const path = hash.split('?')[0], seg = path.split('/')[1] || '';
  const tab = seg === '' ? '#/' : ['results', 'sessions', 'session', 'report'].includes(seg) ? '#/results' : seg === 'learn' ? '#/learn' : ['settings', 'about', 'trust', 'import'].includes(seg) ? '#/settings' : '#/';
  const side = EXAMS.find((e) => path === e.href || path === '#/tests/' + e.key || path === '#/' + e.key) ? (EXAMS.find((e) => path === e.href || path === '#/tests/' + e.key || path === '#/' + e.key)).href : tab;
  document.querySelectorAll('#tabbar [data-href]').forEach((a) => (a.dataset.href === tab ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  document.querySelectorAll('#side [data-href]').forEach((a) => (a.dataset.href === side ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));
  const ex = EXAMS.find((e) => e.href === side);
  const names = { '#/': 'الفحوص', '#/results': 'نتائجي', '#/learn': 'تعلّم', '#/settings': 'الإعدادات' };
  document.getElementById('where').textContent = seg === 'welcome' ? BRAND.name : ex ? ex.title : seg === 'session' ? 'تفاصيل الجلسة' : seg === 'report' ? 'تقرير الجلسة' : names[tab] || BRAND.name;
}
async function render() {
  const my = ++token, hash = location.hash || '#/', view = document.getElementById('view');
  if (!ctx.profile && hash !== '#/welcome') { location.hash = '#/welcome'; return; }          // موافقة واحدة عند أول تشغيل (بلا اسم)
  if (ctx.profile && hash === '#/welcome') { location.hash = '#/'; return; }
  if (cleanup) { try { cleanup(); } catch {} cleanup = null; }
  mark(hash);
  for (const [re, load] of ROUTES) {
    const m = hash.match(re);
    if (!m) continue;
    view.replaceChildren(h('div', { class: 'boot' }, 'جارٍ التحميل…'));
    try {
      const mod = await load();
      if (my !== token) return;
      const node = h('div', {});
      view.replaceChildren(node);
      cleanup = (await mod.default(node, m.slice(1))) || null;
      view.focus({ preventScroll: true }); window.scrollTo(0, 0);
    } catch (e) {
      if (my === token) view.replaceChildren(h('div', { class: 'alert err' }, icon('alert'), h('p', {}, e.message || 'تعذّر تحميل الصفحة')));
    }
    return;
  }
  view.replaceChildren(h('div', { class: 'card' }, h('h2', {}, 'الصفحة غير موجودة'), h('a', { class: 'btn primary', href: '#/' }, 'العودة للرئيسية')));
}
function loginView() {
  const view = document.getElementById('view');
  document.getElementById('side').replaceChildren(); document.getElementById('tabbar').replaceChildren();
  const pin = h('input', { class: 'input', type: 'password', id: 'pin', inputMode: 'numeric', autocomplete: 'current-password', 'aria-label': 'رمز الدخول' });
  const err = h('p', { class: 'small', style: 'color:var(--refer);min-height:1.5em', role: 'alert' });
  const go = async () => { try { await api.login(pin.value); location.reload(); } catch (e) { err.textContent = e.message; pin.select(); } };
  pin.addEventListener('keydown', (e) => e.key === 'Enter' && go());
  view.replaceChildren(h('div', { class: 'card', style: 'max-width:420px;margin:12vh auto 0;text-align:center' },
    h('div', { class: 'brand', style: 'justify-content:center' }, h('img', { class: 'mark', src: '/static/icon.svg', alt: '' }), BRAND.name),
    h('p', { class: 'muted' }, 'أدخل رمز الدخول إلى المنصة'), h('div', { class: 'field' }, pin), err, h('button', { class: 'btn primary lg', style: 'width:100%', onclick: go }, 'دخول')));
  pin.focus();
}
async function boot() {
  theme();
  setAuthHandler(() => loginView());
  try { ctx.state = await api.state(); } catch (e) { document.getElementById('view').replaceChildren(h('div', { class: 'alert err' }, icon('alert'), h('p', {}, e.message))); return; }
  if (ctx.state.auth_required && !ctx.state.authed) return loginView();
  ctx.config = await api.config();
  try { ctx.profile = (await api.patients())[0] || null; } catch { ctx.profile = null; }
  chrome();
  addEventListener('hashchange', render);
  render();
  if (!ctx.state.weights_ok) toast('ملف النموذج غير موجود: التحليل غير متاح', true);
}
boot();
