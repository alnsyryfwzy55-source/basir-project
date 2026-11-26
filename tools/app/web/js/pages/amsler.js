// شبكة أمسلر (ADR-47): خلية 5 ملم بالحجم الحقيقي من كثافة شاشة الهاتف (بلا سؤال عن قطر الشاشة)، عين بعين، علامات باللمس.
import { h, icon, toast } from '../ui.js';
import { api } from '../api.js';
import { ctx } from '../main.js';
import { head, intro, result, needsApp } from '../examkit.js';
import { screenScale } from '../device.js';

const QUESTIONS = [['wavy', 'هل بدت بعض الخطوط متموّجة أو منحنية؟'], ['missing', 'هل اختفت منطقة أو بدت معتمة؟'], ['blurry', 'هل بدت منطقة ضبابية أو باهتة؟'], ['no_center', 'هل لم تستطع رؤية النقطة المركزية؟']];

export default async function (root) {
  const sc = screenScale();
  if (!sc) { root.append(needsApp('شبكة أمسلر')); return; }
  const cfg = (await fetch('/api/p/screen-tests/config', { credentials: 'same-origin' }).then((r) => r.json())).amsler || { cell_mm: 5, distance_mm: 300, cells: 20 };
  const box = h('div');
  root.append(box);
  const eyes = {};
  let eye = 'OD', n = cfg.cells;

  function showIntro() {
    for (const k of Object.keys(eyes)) delete eyes[k];
    eye = 'OD';
    box.replaceChildren(intro({ ic: 'grid', title: 'شبكة أمسلر', minutes: '≈ 3 دقائق',
      what: 'شبكة من مربعات صغيرة تكشف تشوهاً أو بقعة غائبة في مركز الرؤية. تُستعمل لمتابعة البقعة الصفراء في الشبكية، وهي من أبسط الفحوص الذاتية المعروفة.',
      gets: 'تعرف إن كانت الخطوط مستقيمة ومتصلة لعينيك، وهل ما رأيته يستحق مراجعة الطبيب.',
      needs: [`أمسك الهاتف على بعد نحو ${Math.round(cfg.distance_mm / 10)} سم من عينك (طول الساعد).`, 'ضع نظارة القراءة إن كنت تستعملها، وإضاءة جيدة.', 'غطِّ إحدى العينين بكفك دون ضغط، وانظر إلى النقطة السوداء في وسط الشبكة طوال الوقت.', 'تلمس الخلايا التي تبدو متموّجة أو غائبة أو ضبابية لتعليمها.'],
      note: 'تقدير أولي مساعد ولا يغني عن فحص الطبيب. إن ظهر تشوه جديد فجأة فراجع الطبيب سريعاً.', onStart: () => step() }));
  }

  function step() {
    const dpr = sc.dpr, cell = cfg.cell_mm * sc.cssPerMm;                              // بكسل CSS لكل خلية بالحجم الحقيقي
    const avail = Math.min(innerWidth - 32, innerHeight - 360);
    n = cfg.cells;
    while (n > 8 && n * cell > avail) n--;                                           // شاشة صغيرة: خلايا أقل بالحجم الحقيقي نفسه
    const size = Math.round(n * cell);
    const cv = h('canvas', { width: Math.round(size * dpr), height: Math.round(size * dpr), style: `width:${size}px;height:${size}px;touch-action:none;background:#fff;border:1px solid #888;display:block;margin:0 auto`, 'aria-label': 'شبكة أمسلر' });
    const ctx2 = cv.getContext('2d');
    const marks = new Set(), answers = {}, cnt = h('span', {}, 'العلامات: 0');
    let paint = null;
    const draw = () => {
      ctx2.setTransform(dpr, 0, 0, dpr, 0, 0); ctx2.fillStyle = '#fff'; ctx2.fillRect(0, 0, size, size);
      ctx2.fillStyle = 'rgba(214,40,40,.45)'; marks.forEach((k) => { const [r, c] = k.split(',').map(Number); ctx2.fillRect(c * cell, r * cell, cell, cell); });
      ctx2.strokeStyle = '#111'; ctx2.lineWidth = 1; ctx2.beginPath();
      for (let i = 0; i <= n; i++) { const p = Math.round(i * cell) + 0.5; ctx2.moveTo(p, 0); ctx2.lineTo(p, size); ctx2.moveTo(0, p); ctx2.lineTo(size, p); }
      ctx2.stroke(); ctx2.fillStyle = '#111'; ctx2.beginPath(); ctx2.arc(size / 2, size / 2, Math.max(3, cell * 0.16), 0, Math.PI * 2); ctx2.fill();
      cnt.textContent = `العلامات: ${marks.size}`;
    };
    const at = (e) => { const r = cv.getBoundingClientRect(), c = Math.floor(((e.clientX - r.left) / r.width) * n), w = Math.floor(((e.clientY - r.top) / r.height) * n); return w >= 0 && w < n && c >= 0 && c < n ? `${w},${c}` : null; };
    cv.addEventListener('pointerdown', (e) => { const k = at(e); if (!k) return; cv.setPointerCapture(e.pointerId); paint = !marks.has(k); paint ? marks.add(k) : marks.delete(k); draw(); });
    cv.addEventListener('pointermove', (e) => { if (paint === null) return; const k = at(e); if (!k) return; paint ? marks.add(k) : marks.delete(k); draw(); });
    ['pointerup', 'pointercancel'].forEach((ev) => cv.addEventListener(ev, () => { paint = null; }));
    draw();
    const last = eye === 'OS';
    const checks = QUESTIONS.map(([k, label]) => h('label', { class: 'check', style: 'margin:.4rem 0' }, h('input', { type: 'checkbox', onchange: (e) => { answers[k] = e.target.checked; } }), h('span', {}, label)));
    box.replaceChildren(h('div', { class: 'exam' }, head('شبكة أمسلر', '#/'), h('div', { class: 'xprog' }, h('i', { style: `width:${eye === 'OD' ? 25 : 75}%` })),
      h('div', { class: 'alert info' }, icon('info'), h('p', {}, eye === 'OD' ? 'غطِّ العين اليسرى بكفك، وانظر بالعين اليمنى إلى النقطة السوداء.' : 'الآن غطِّ العين اليمنى، وانظر بالعين اليسرى إلى النقطة السوداء.')),
      h('div', { class: 'isec', style: 'text-align:center' }, cv), h('div', { class: 'row between small muted' }, cnt, h('button', { class: 'btn', onclick: () => { marks.clear(); draw(); } }, 'مسح العلامات')),
      h('div', { class: 'isec' }, h('h3', {}, 'ماذا رأيت؟'), checks),
      h('div', { class: 'cta' }, h('button', { class: 'bigbtn', onclick: async (e) => {
        eyes[eye] = { marks: [...marks].map((k) => k.split(',').map(Number)), answers: { ...answers } };
        if (!last) { eye = 'OS'; step(); window.scrollTo(0, 0); return; }
        e.currentTarget.disabled = true;
        try { const r = await api.amslerEvaluate({ n, patient_id: ctx.profile.id, eyes }); const s = r.summary; box.replaceChildren(result({ level: s.overall.level, title: s.overall.title, message: s.overall.message, items: s.items || [], evidenceKey: 'amsler', again: showIntro })); }
        catch (err) { toast(err.message, true); e.currentTarget.disabled = false; }
      } }, last ? 'عرض النتيجة' : 'العين الأخرى'))));
  }
  showIntro();
}
