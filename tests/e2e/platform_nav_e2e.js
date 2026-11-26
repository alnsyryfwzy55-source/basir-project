// E2E يدوي: لوحة جانبية بتبويبات الفحوص ومركز الفحوص (خادم 8799). node platform_nav_e2e.js
const { chromium } = require('playwright');
const S = process.env.E2E_OUT || '/tmp', B = 'http://127.0.0.1:8799';
(async () => {
  const browser = await chromium.launch({ args: ['--no-sandbox'] });
  const errs = [];
  const track = (p) => { p.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text()); }); p.on('pageerror', (e) => errs.push('pageerror: ' + e.message)); p.on('response', (r) => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); }); };
  const d = await (await browser.newContext({ viewport: { width: 1360, height: 860 } })).newPage(); track(d);
  await d.goto(B + '/'); await d.waitForSelector('.hub');
  console.log('بطاقات المركز:', await d.locator('.xcard').count(), '| تبويبات الجانب:', (await d.locator('.nav a').allInnerTexts()).map((t) => t.replace(/\n/g, ' · ')).join(' | '));
  await d.screenshot({ path: S + '/n_home.png' });
  for (const [label, hash, title] of [['حدة البصر', '#/tests/va', 'حدة البصر'], ['شبكة أمسلر', '#/tests/amsler', 'شبكة أمسلر'], ['رؤية الألوان', '#/tests/color', 'رؤية الألوان'], ['قصر النظر', '#/tests/farpoint', 'قصر النظر']]) {
    await d.locator('.nav a', { hasText: label }).first().click(); await d.waitForSelector('#view h1');
    console.log(label, '→', d.url().split('#')[1], '| h1:', await d.textContent('#view h1'), '| بطاقات:', await d.locator('#view .card h2').count(), '| تبويب نشط:', (await d.locator('.nav a[aria-current=page]').innerText()).split('\n')[0]);
  }
  await d.screenshot({ path: S + '/n_exam.png' });
  await d.locator('.nav a', { hasText: 'فحص العينين بالصورة' }).click(); await d.waitForSelector('#age, .stepper');
  console.log('فحص بالصورة:', d.url().split('#')[1]);
  const m = await (await browser.newContext({ viewport: { width: 412, height: 860 }, deviceScaleFactor: 2, isMobile: true })).newPage(); track(m);
  await m.goto(B + '/'); await m.waitForSelector('.hub'); await m.screenshot({ path: S + '/n_mobile.png' });
  console.log('ERRORS:', errs.length ? errs.join('\n') : 'none');
  await browser.close();
})();
