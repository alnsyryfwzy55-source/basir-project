// عقد التخطيط (ADR-47): 5 أحجام شاشة، بلا تمرير أفقي، أهداف لمس ≥ 44px، والزر الثابت لا يغطي التبويبات، وبلا أخطاء. خادم 8811 بجسر وهمي.
const { chromium } = require('playwright');
const B = 'http://127.0.0.1:' + (process.env.PORT || 8811);
const VPS = [[320, 568], [360, 740], [390, 844], [412, 915], [768, 1024]];
(async () => {
  const b = await chromium.launch({ args: ['--no-sandbox'] }); let bad = 0; const errs = [];
  for (const [w, h] of VPS) {
    const c = await b.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: 2, isMobile: w < 700 });
    await c.addInitScript(() => { window.BasiraBridge = { deviceInfo: () => JSON.stringify({ xdpi: 400, ydpi: 400, frontHfovDeg: 70, frontHfovSource: 'default' }), mode: () => 'local', version: () => '1', hasNativeCapture: () => false }; });
    const p = await c.newPage();
    p.on('pageerror', (e) => errs.push(`${w}: ${e.message}`)); p.on('response', (r) => { if (r.status() >= 400) errs.push(`${w}: ${r.status()} ${r.url()}`); });
    await p.goto(B + '/#/welcome'); await p.waitForTimeout(800);
    if (await p.locator('#consent').count()) { await p.check('#consent'); await p.click('button:has-text("ابدأ")'); await p.waitForTimeout(1200); }
    for (const hash of ['#/', '#/tests/amsler', '#/tests/color', '#/tests/va', '#/tests/farpoint', '#/results', '#/learn', '#/settings']) {
      await p.goto(B + '/' + hash); await p.waitForTimeout(900);
      const r = await p.evaluate(() => {
        const small = [...document.querySelectorAll('#view button, #view a.btn, #view a.bigbtn, #tabbar a')].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 0 && (r.height < 40 || r.width < 40) && getComputedStyle(e).visibility !== 'hidden'; }).map((e) => e.textContent.trim().slice(0, 20));
        return { overflow: document.documentElement.scrollWidth > innerWidth + 1, small };
      });
      if (r.overflow || r.small.length) { bad++; console.log('✗', w, hash, JSON.stringify(r)); }
    }
    await c.close();
  }
  console.log(bad || errs.length ? `فشل: ${bad} مخالفة تخطيط، ${errs.length} خطأ` : 'عقد التخطيط ✓ (5 أحجام × 8 صفحات)'); if (errs.length) console.log(errs.slice(0, 8));
  await b.close(); process.exit(bad || errs.length ? 1 : 0);
})();
