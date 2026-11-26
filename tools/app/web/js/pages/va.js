// حدة البصر القريبة (ADR-47): على نحو 40 سم، الكاميرا الأمامية تقيس المسافة فلا يُطلب من المستخدم شيء، والإجابة بأزرار لمس.
// المحرك (التجارب والقرار) نواة بايثون عبر /api/start و/api/trial و/api/answer؛ حجم الحلقة من كثافة شاشة الهاتف (xdpi).
import { h, icon, toast } from '../ui.js';
import { api } from '../api.js';
import { ctx } from '../main.js';
import { head, intro, result, needsApp } from '../examkit.js';
import { screenScale } from '../device.js';
import { startDistance } from '../distance.js';

const TARGET_CM = 40, TOL_SETUP = 0.1, TOL_TRIAL = 0.18;
const post = async (p, b) => (await fetch(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) })).json();

export function gauge(target) {
  const num = h('div', { class: 'num' }, '—'), cue = h('div', { class: 'cue' }, 'ضع وجهك أمام الكاميرا الأمامية');
  const node = h('div', { class: 'distbox', 'data-s': 'none', 'aria-live': 'polite' }, h('div', { class: 'small muted' }, `المسافة المطلوبة ≈ ${target} سم`), num, cue);
  return { node, state(cm, tol) {
    let s = 'none', t = 'ضع وجهك أمام الكاميرا الأمامية';
    if (cm != null) { const r = (cm - target) / target; s = Math.abs(r) <= tol ? 'ok' : r < 0 ? 'near' : 'far'; t = s === 'ok' ? 'ممتاز، ثبّت هاتفك' : s === 'near' ? 'ابتعد قليلاً' : 'اقترب قليلاً'; }
    node.dataset.s = s; num.textContent = cm == null ? '—' : Math.round(cm) + ' سم'; cue.textContent = t; return s;
  } };
}

export default async function (root) {
  const sc = screenScale();
  if (!sc) { root.append(needsApp('حدة البصر القريبة')); return; }
  const box = h('div');
  root.append(box);
  let sensor = null, dead = false, wears = false;
  const stopSensor = () => { try { sensor?.stop(); } catch { /* */ } sensor = null; };
  const glasses = h('input', { type: 'checkbox', id: 'gl', onchange: (e) => { wears = e.target.checked; } });

  function showIntro() {
    box.replaceChildren(intro({ ic: 'eye', title: 'حدة البصر القريبة', minutes: '≈ 4 دقائق',
      what: 'يقيس مدى وضوح نظرك القريب: تحدّد اتجاه فتحة حلقة تصغر تدريجياً، عيناً بعين.',
      gets: 'تقدير لحدة بصر كل عين، وهل تحتاج إلى فحص عند الطبيب.',
      needs: ['إضاءة جيدة، وهاتف ثابت بكلتا اليدين على بعد نحو 40 سم (ذراع مثنية).', 'نظارة القراءة إن كنت تستعملها.', 'الكاميرا الأمامية تقيس بُعدك وتخبرك متى تقترب أو تبتعد؛ لا صورة تُحفظ ولا تُرسل.'],
      extra: h('label', { class: 'check isec', for: 'gl' }, glasses, h('span', {}, 'أرتدي نظارتي أو عدساتي الآن')),
      note: 'تقدير أولي مساعد ولا يغني عن فحص النظر لدى الطبيب.', onStart: (b) => begin(b) }));
  }

  async function begin(btn) {
    btn.disabled = true;
    const g = gauge(TARGET_CM);
    box.replaceChildren(h('div', { class: 'exam' }, head('حدة البصر القريبة'), h('p', { class: 'muted', style: 'margin:0' }, 'أمسك الهاتف أمام وجهك. يبدأ الفحص تلقائياً بعد ثانية من الثبات على المسافة الصحيحة.'), g.node));
    let okSince = null, started = false;
    try {
      sensor = await startDistance(async (r) => {
        if (dead || started) return;
        const s = g.state(r.cm, TOL_SETUP);
        if (s === 'ok') { okSince ??= performance.now(); if (performance.now() - okSince > 1000) { started = true; await run(); } } else okSince = null;
      });
    } catch (e) { box.replaceChildren(h('div', { class: 'exam' }, head('حدة البصر القريبة'), h('div', { class: 'alert err' }, icon('alert'), h('p', {}, 'تعذّر تشغيل الكاميرا الأمامية: ' + (e.message || e.name) + '. اسمح للتطبيق باستعمال الكاميرا ثم أعد المحاولة.')), h('button', { class: 'bigbtn', onclick: showIntro }, 'عودة'))); }
  }

  async function run() {
    const r0 = await post('/api/start', { distance_mm: TARGET_CM * 10, px_per_mm: sc.physPerMm, screen_w_px: Math.round(screen.width * sc.dpr), screen_h_px: Math.round(screen.height * sc.dpr), pinhole: false, wears_correction: wears });
    if (r0.error) { toast(r0.error, true); return showIntro(); }
    const g = gauge(TARGET_CM), img = h('img', { alt: 'حلقة الاختبار', draggable: false, style: 'visibility:hidden' }), stage = h('div', { class: 'optstage' }, img), msg = h('p', { class: 'muted', style: 'margin:0;min-height:1.6em;text-align:center' });
    const pad = h('div', { class: 'dpad' }, ...[['', 'gap'], ['↑', 'up'], ['', 'gap'], ['←', 'left'], ['لا أرى', 'none'], ['→', 'right'], ['', 'gap'], ['↓', 'down'], ['', 'gap']].map(([t, d]) => (d === 'gap' ? h('span', { class: 'gap' }) : h('button', { class: d === 'none' ? 'mid' : '', 'aria-label': t, onclick: () => answer(d) }, t))));
    const holder = h('div', { class: 'exam' }, head('حدة البصر القريبة'), g.node, stage, msg, pad);
    box.replaceChildren(holder);
    let t0 = 0, ready = false, inRange = true;
    const setRange = (cm) => { const s = g.state(cm, TOL_TRIAL); inRange = s === 'ok'; img.style.visibility = inRange && ready ? 'visible' : 'hidden'; if (inRange && ready && !t0) t0 = performance.now(); if (!inRange) t0 = 0; };
    sensor.setHandler((r) => { if (!dead) setRange(r.cm); });                      // الحساس نفسه يستمر: لا إعادة تشغيل للكاميرا
    async function next() {
      const t = await (await fetch('/api/trial')).json();
      if (t.state === 'switch') {
        ready = false; img.style.visibility = 'hidden'; pad.hidden = true; stage.hidden = true;
        const go = h('button', { class: 'bigbtn', onclick: async () => { go.disabled = true; await post('/api/ready'); pad.hidden = false; stage.hidden = false; msg.textContent = ''; next(); } }, 'جاهز');
        msg.replaceChildren(h('b', {}, t.message || 'بدّل العين'), h('div', { style: 'margin-top:.8rem' }, go)); return;
      }
      if (t.state === 'finished') return finish(t.result);
      ready = false; t0 = 0;
      img.onload = () => { img.style.width = img.naturalWidth / sc.dpr + 'px'; img.style.height = img.naturalHeight / sc.dpr + 'px'; ready = true; img.style.visibility = inRange ? 'visible' : 'hidden'; if (inRange) t0 = performance.now(); };
      img.src = '/trial.png?i=' + t.index;
    }
    async function answer(d) {
      if (!ready || !inRange || !t0) return;
      ready = false; const rt = performance.now() - t0;
      await post('/api/answer', { dir: d, rt_ms: rt }); next();
    }
    msg.textContent = 'اختر اتجاه فتحة الحلقة. إن لم تتبيّنها فاضغط «لا أرى».';
    next();
  }

  async function finish(r) {
    stopSensor();
    const S = r.summary;
    try { await post('/api/p/screen-tests', { patient_id: ctx.profile.id, kind: 'va', summary: S, detail: { decision: r.decision, refractive: r.refractive, calibration: { cal_source: 'xdpi', px_per_mm: sc.physPerMm, distance_mm: TARGET_CM * 10 } } }); } catch { /* حفظ النتيجة غير حرج */ }
    box.replaceChildren(result({ level: S.overall.level, title: S.overall.title, message: S.overall.message, items: S.items || [], evidenceKey: 'va', again: showIntro }));
  }

  showIntro();
  return () => { dead = true; stopSensor(); };
}
