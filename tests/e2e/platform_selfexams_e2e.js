// مسار الفحوص الذاتية بمتصفح وجسر وهمي: أمسلر كاملاً، رؤية الألوان كاملة (9 لوحات)، وبدء حدة البصر دون أي سؤال عن الشاشة. خادم 8811.
const { chromium } = require('playwright');
const B = 'http://127.0.0.1:' + (process.env.PORT || 8811);
(async () => {
  const b = await chromium.launch({ args: ['--no-sandbox', '--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] });
  const c = await b.newContext({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2.6, isMobile: true, permissions: ['camera'] });
  await c.addInitScript(() => { window.BasiraBridge = { deviceInfo: () => JSON.stringify({ xdpi: 400, ydpi: 400, frontHfovDeg: 70, frontHfovSource: 'default' }), mode: () => 'local', version: () => '1', hasNativeCapture: () => false }; });
  const p = await c.newPage(); const errs = [];
  p.on('pageerror', (e) => errs.push(e.message)); p.on('response', (r) => { if (r.status() >= 400) errs.push(r.status() + ' ' + r.url()); });
  await p.goto(B + '/#/welcome'); await p.waitForTimeout(800);
  if (await p.locator('#consent').count()) { await p.check('#consent'); await p.click('button:has-text("ابدأ")'); await p.waitForTimeout(1200); }
  // أمسلر
  await p.goto(B + '/#/tests/amsler'); await p.click('button:has-text("ابدأ الفحص")');
  await p.waitForSelector('canvas'); const bb = await p.locator('canvas').boundingBox();
  const mm = bb.width / 20 / (400 / 25.4 / 2.6);          // خلية 5 ملم بالحجم الحقيقي ⇒ عرض الشبكة 100 ملم
  console.log('عرض الشبكة بالملم ≈', (bb.width / (400 / 25.4 / 2.6)).toFixed(0));
  await p.mouse.click(bb.x + bb.width / 2 + 30, bb.y + bb.height / 2 + 30); await p.click('text=العين الأخرى'); await p.waitForSelector('canvas'); await p.click('text=عرض النتيجة');
  await p.waitForSelector('.reslt, .result', { timeout: 15000 }); console.log('أمسلر النتيجة:', (await p.textContent('.reslt h2, .result h2')).trim());
  // ألوان: تسع لوحات
  await p.goto(B + '/#/tests/color'); await p.click('button:has-text("ابدأ الفحص")');
  for (let i = 0; i < 9; i++) { await p.waitForSelector('img[alt^="لوحة"]'); const btn = p.locator('button:has-text("لا أرى رقماً")'); await btn.click(); await p.waitForTimeout(500); }
  await p.waitForSelector('.reslt, .result', { timeout: 15000 }); console.log('ألوان النتيجة:', (await p.textContent('.reslt h2, .result h2')).trim());
  // حدة البصر: لا سؤال عن قطر الشاشة
  await p.goto(B + '/#/tests/va'); await p.click('button:has-text("ابدأ الفحص")'); await p.waitForTimeout(2500);
  const txt = await p.evaluate(() => document.body.innerText); console.log('سؤال القطر:', /بوصة|قطر الشاشة/.test(txt) ? 'ظهر ✗' : 'لا ✓');
  // قصر النظر: تبدأ الكاميرا الأمامية بلا أخطاء (الكاميرا الوهمية بلا وجه ⇒ «—» وهذا المتوقع)
  await p.goto(B + '/#/tests/farpoint'); await p.click('button:has-text("ابدأ الفحص")'); await p.waitForSelector('.distbox', { timeout: 10000 }); await p.waitForTimeout(3000);
  console.log('قصر النظر: مؤشر المسافة', (await p.textContent('.distbox')).replace(/\s+/g, ' ').trim());
  console.log('أخطاء:', errs); await b.close(); process.exit(errs.length || /بوصة|قطر الشاشة/.test(txt) ? 1 : 0);
})();
