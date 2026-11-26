// قصر النظر (ADR-47): تبتعد بالهاتف حتى يبدأ الحرف بالغموض، والكاميرا الأمامية تقيس المسافة وحدها (بلا بطاقة ولا زاوية كاميرا من المستخدم).
// حجم الحرف من كثافة الشاشة (xdpi)؛ التقدير بنواة بايثون (/api/farpoint)؛ مداه مقيَّد بطول ذراعك وهذا مذكور في النتيجة.
import { h, icon } from '../ui.js';
import { ctx } from '../main.js';
import { head, progress, intro, result, needsApp } from '../examkit.js';
import { screenScale } from '../device.js';
import { startDistance } from '../distance.js';

const SIZES = [1.5, 3, 6, 6, 3, 1.5], OR = ['right', 'down', 'left', 'up'];
const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
const post = async (p, b) => (await fetch(p, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(b || {}) })).json();

export default async function (root) {
  const sc = screenScale();
  if (!sc) { root.append(needsApp('قصر النظر')); return; }
  const box = h('div');
  root.append(box);
  let sensor = null, dead = false;
  const stop = () => { try { sensor?.stop(); } catch { /* */ } sensor = null; };

  function showIntro() {
    box.replaceChildren(intro({ ic: 'activity', title: 'قصر النظر', minutes: '≈ 3 دقائق',
      what: 'تقدير تقريبي لقصر النظر: تبتعد بالهاتف ببطء وأنت تنظر إلى حلقة، وتتوقف عندما يبدأ شكلها بالغموض. الكاميرا الأمامية تقيس المسافة وتسجلها وحدها.',
      gets: 'تقدير لنقطة وضوحك البعيدة، وهل يُحتمل قصر نظر يستحق فحص الطبيب. يتكرر ست مرات بأحجام مختلفة.',
      needs: ['اخلع نظارتك أو عدساتك لهذا الفحص.', 'إضاءة جيدة ووجه ظاهر للكاميرا الأمامية.', 'مدى القياس هو أبعد ما تصل إليه ذراعك: إن لم يغمض الحرف حتى آخر المدى فهذا غالباً يعني لا قصر نظر ظاهر.'],
      note: 'تقدير أولي مساعد ولا يغني عن فحص النظر لدى الطبيب.', onStart: (b) => begin(b) }));
  }

  async function begin(btn) {
    btn.disabled = true;
    const num = h('div', { class: 'num' }, '—'), cue = h('div', { class: 'cue' }, 'ضع وجهك أمام الكاميرا الأمامية'), note = h('div', { class: 'small muted' });
    const gaugeNode = h('div', { class: 'distbox', 'data-s': 'none', 'aria-live': 'polite' }, h('div', { class: 'small muted' }, 'المسافة الحالية'), num, note);
    const img = h('img', { alt: 'حلقة الاختبار', draggable: false }), stage = h('div', { class: 'optstage' }, img), hint = h('p', { style: 'text-align:center;font-weight:700;margin:0;min-height:1.7em' }), step = h('div', { class: 'small muted', style: 'text-align:center' });
    const bar = h('div', { class: 'xprog' }, h('i', { style: 'width:0%' }));
    const mark = h('button', { class: 'bigbtn sec', onclick: () => markNow() }, icon('check'), 'سجّل الآن'), redo = h('button', { class: 'bigbtn sec', onclick: () => redoTrial() }, icon('refresh'), 'أعد هذه المحاولة');
    box.replaceChildren(h('div', { class: 'exam' }, head('قصر النظر'), gaugeNode, bar, step, stage, hint, h('div', { class: 'row' }, mark, redo)));

    let lastD = null, hist = [], trial = 0, t0Dist = null, res = [], captured = false, waitingBack = false;
    const ppm = sc.physPerMm;
    function next(first) {
      if (trial >= SIZES.length) return finish();
      captured = false; waitingBack = !first; t0Dist = null;
      bar.firstChild.style.width = (100 * trial / SIZES.length) + '%'; step.textContent = `المحاولة ${trial + 1} من ${SIZES.length}`;
      img.onload = () => { img.style.width = img.naturalWidth / sc.dpr + 'px'; };
      img.src = `/farpoint.png?px_per_mm=${ppm.toFixed(3)}&stroke_mm=${SIZES[trial]}&o=${OR[Math.floor(Math.random() * 4)]}&t=${Date.now()}`;
      hint.textContent = waitingBack ? 'اقترب من وجهك لتبدأ المحاولة التالية' : 'ابتعد ببطء حتى يبدأ الغموض، ثم توقف ثانيتين';
    }
    const stable = () => { const hh = hist.filter((x) => performance.now() - x[0] < 2000); if (hh.length < 7) return null; const v = hh.map((x) => x[1]), m = med(v); return (Math.max(...v) - Math.min(...v)) / m < 0.05 ? m : null; };
    function beep() { try { const c = new AudioContext(), o = c.createOscillator(); o.frequency.value = 880; o.connect(c.destination); o.start(); setTimeout(() => o.stop(), 150); } catch { /* */ } }
    function capture(d) { captured = true; res.push(d); beep(); hint.textContent = `سُجّل: ${Math.round(d)} سم ✓`; trial++; setTimeout(() => !dead && next(false), 1200); }
    function markNow() { if (lastD != null && !captured) capture(lastD); }
    function redoTrial() { if (captured) return; t0Dist = null; hist = []; }
    function tick() {
      if (captured || trial >= SIZES.length || lastD == null) return;
      if (waitingBack) { if (lastD < (res.length ? res[res.length - 1] * 0.8 : 1e9) || lastD < 45) { waitingBack = false; hint.textContent = 'ابتعد ببطء حتى يبدأ الغموض، ثم توقف ثانيتين'; } return; }
      if (t0Dist == null) { t0Dist = lastD; return; }
      const m = stable(); if (m && m > t0Dist * 1.12) capture(m);
    }
    async function finish() {
      stop(); bar.firstChild.style.width = '100%';
      const r = (await post('/api/farpoint', { OD: { sizes_mm: SIZES, dist_cm: res.map((x) => Math.round(x)) } })).OD, S = r.summary;
      try { await post('/api/p/screen-tests', { patient_id: ctx.profile.id, kind: 'farpoint', summary: { overall: S, items: [] }, detail: { far_point: r.far_point_m, distances_cm: res.map((v) => Math.round(v)), class: r.class } }); } catch { /* */ }
      const items = r.ok ? [{ title: 'النقطة البعيدة المقدّرة', message: `${(r.far_point_m * 100).toFixed(0)} سم (المسافات المسجلة: ${res.map((v) => Math.round(v)).join('، ')} سم)` }] : [];
      box.replaceChildren(result({ level: S.level, title: S.title, message: S.message, items, evidenceKey: 'farpoint', again: showIntro }));
    }
    try {
      sensor = await startDistance((r) => {
        if (dead) return;
        if (r.cm == null) { lastD = null; num.textContent = '—'; gaugeNode.dataset.s = 'none'; note.textContent = 'ضع وجهك أمام الكاميرا'; return; }
        lastD = r.cm; hist.push([performance.now(), r.cm]); hist = hist.filter((x) => performance.now() - x[0] < 2600);
        num.textContent = Math.round(r.cm) + ' سم'; note.textContent = '±' + Math.round((r.relUnc || 0.1) * 100) + '%'; gaugeNode.dataset.s = 'ok'; tick();
      });
      next(true);
    } catch (e) { box.replaceChildren(h('div', { class: 'exam' }, head('قصر النظر'), h('div', { class: 'alert err' }, icon('alert'), h('p', {}, 'تعذّر تشغيل الكاميرا الأمامية: ' + (e.message || e.name))), h('button', { class: 'bigbtn', onclick: showIntro }, 'عودة'))); }
  }

  showIntro();
  return () => { dead = true; stop(); };
}
