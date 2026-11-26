// اختبار رؤية الألوان (أحمر/أخضر): 9 لوحات مولَّدة على الخادم، الإجابات الصحيحة لا تصل المتصفح قبل النهاية.
import { h, icon, toast, levelChip, LEVEL } from '../ui.js';
import { api } from '../api.js';

import { head, intro, result as kitResult } from '../examkit.js';
import { ctx } from '../main.js';

export default async function (root) {
  const pid = ctx.profile.id;
  let tid = null, n = 0, idx = 0, typed = '', dead = false;
  const box = h('div', {});
  root.append(box);
  const back = '#/';

  function showIntro() {
    const forced = matchMedia('(forced-colors: active)').matches;
    box.replaceChildren(intro({ ic: 'palette', title: 'رؤية الألوان', minutes: '≈ 2 دقائق',
      what: 'لوحات من نقاط ملونة يختبئ فيها رقم. يقرؤه من يميّز الأحمر والأخضر جيداً، ويصعب على من يعاني ضعفاً في إدراكهما.',
      gets: 'تعرف إن كانت رؤيتك للأحمر والأخضر طبيعية، وهل تحتاج فحصاً عند الطبيب. تسع لوحات.',
      needs: ['سطوع الشاشة بأعلى مستوى، وعطّل مرشح الضوء الأزرق ووضع الليل.', 'النظارة المعتادة وإضاءة غرفة عادية بلا انعكاس على الشاشة.', 'اضغط الرقم الذي تراه، وإن لم ترَ رقماً فاضغط «لا أرى رقماً». لا تخمّن طويلاً.'],
      extra: forced ? h('div', { class: 'alert warn' }, icon('alert'), h('p', {}, 'مرشح ألوان النظام مفعّل وسيغيّر الألوان. عطّله ثم أعد فتح الصفحة.')) : null,
      note: 'ضعف الألوان شائع ولا يعني بالضرورة مرضاً في العين.',
      onStart: async (b) => { b.disabled = true; try { const r = await api.colorStart(pid); tid = r.id; n = r.n; idx = 0; typed = ''; plate(); } catch (err) { toast(err.message, true); b.disabled = false; } } }));
  }

  function plate() {
    if (dead) return;
    const url = (i) => `/api/p/color/${tid}/plate/${i}`;
    if (idx + 1 < n) new Image().src = url(idx + 1);                                  // تحميل مسبق للوحة التالية
    const img = h('img', { src: url(idx), alt: `لوحة ${idx + 1}`, style: 'width:min(86vw,520px);aspect-ratio:1;border-radius:50%;background:#eceef0;display:block;margin:0 auto', draggable: false });
    const disp = h('div', { class: 'cdisp', 'aria-live': 'polite' });
    const paint = () => { disp.textContent = typed || '—'; next.disabled = !typed; };
    const key = (d) => h('button', { class: 'btn key', onclick: () => { if (typed.length < 2) { typed += d; paint(); } } }, d);
    const next = h('button', { class: 'btn primary key wide', disabled: true, onclick: () => submit(typed) }, idx + 1 < n ? 'التالي' : 'إنهاء');
    const pad = h('div', { class: 'keypad' }, ['1', '2', '3', '4', '5', '6', '7', '8', '9'].map(key), h('button', { class: 'btn key', onclick: () => { typed = typed.slice(0, -1); paint(); } }, '⌫'), key('0'), next);
    async function submit(a) {
      pad.querySelectorAll('button').forEach((b) => (b.disabled = true));
      try {
        await api.colorAnswer(tid, idx, a);
        if (idx + 1 < n) { idx++; typed = ''; plate(); } else { const r = await api.colorFinish(tid); result(r); }
      } catch (e) { toast(e.message, true); pad.querySelectorAll('button').forEach((b) => (b.disabled = false)); paint(); }
    }
    const none = h('button', { class: 'btn', style: 'width:100%', onclick: () => submit('none') }, 'لا أرى رقماً');
    img.addEventListener('error', () => setTimeout(() => { if (!dead) img.src = url(idx) + '?r=' + Date.now(); }, 800));
    box.replaceChildren(h('div', { class: 'card', style: 'max-width:640px;margin:0 auto;text-align:center' },
      h('div', { class: 'row between' }, h('b', {}, `اللوحة ${idx + 1} من ${n}`), h('div', { class: 'progress', style: 'width:50%' }, h('i', { style: `width:${((idx) / n) * 100}%;animation:none;margin:0` }))),
      h('div', { style: 'margin:1rem 0' }, img), h('div', { class: 'muted small' }, 'اكتب الرقم الذي تراه'), disp, pad, h('div', { style: 'margin-top:.6rem' }, none)));
    paint();
  }

  function result(r) {
    const s = r.summary;
    box.replaceChildren(kitResult({ level: s.overall.level, title: s.overall.title, message: s.overall.message, items: [{ title: 'قرأتَ', message: `${r.correct} من ${r.n_rg} لوحات` }], evidenceKey: 'color', again: showIntro, back }));
  }
  showIntro();
  return () => { dead = true; };
}
