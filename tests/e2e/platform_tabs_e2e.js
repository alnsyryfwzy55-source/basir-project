// E2E يدوي: تبويب لكل مرض في صفحة الجلسة (خادم على 8799). node platform_tabs_e2e.js
const { chromium } = require('playwright');
const S = process.env.E2E_OUT || '/tmp', B = 'http://127.0.0.1:8799';
(async () => {
  const browser = await chromium.launch({ args: ['--no-sandbox'] });
  const errs = [];
  const page = await (await browser.newContext({ viewport: { width: 420, height: 900 } })).newPage();
  page.on('console', (m) => { if (m.type() === 'error') errs.push('console: ' + m.text()); });
  page.on('pageerror', (e) => errs.push('pageerror: ' + e.message));
  page.on('response', (r) => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); });
  await page.goto(B + '/'); await page.waitForSelector('.hero');
  await page.click('text=جلسة تجريبية');
  await page.waitForSelector('.dtabs', { timeout: 90000 }); await page.waitForTimeout(800);
  const names = await page.locator('.dtab').allInnerTexts();
  console.log('tabs:', names.join(' | '));
  await page.screenshot({ path: S + '/t_all.png' });
  for (const n of names.slice(1)) {
    await page.locator('.dtab', { hasText: n }).click(); await page.waitForTimeout(500);
    console.log(n, 'cards:', await page.locator('.dpanel .card').count(), 'svg:', await page.locator('.dpanel svg').count(), 'imgs:', await page.locator('.dpanel img').count());
    await page.screenshot({ path: S + '/t_' + names.indexOf(n) + '.png' });
  }
  console.log('errors:', errs.length ? errs.join('\n') : 'none');
  await browser.close();
})();
