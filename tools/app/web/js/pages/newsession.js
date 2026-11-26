import { h, icon, toast } from '../ui.js';
import { api } from '../api.js';
import { ctx } from '../main.js';
import { mountCamera } from './camera.js';

export default async function (root) {
  const cfg = ctx.config, patients = await api.patients();
  let cam = null, session = null;
  const stepper = (n) => h('div', { class: 'stepper', 'aria-label': 'خطوات الفحص' }, ['التجهيز', 'التصوير', 'النتيجة'].map((t, i) => h('div', { class: 's' + (i + 1 === n ? ' on' : i + 1 < n ? ' done' : '') }, h('b', {}, i + 1 < n ? '✓' : i + 1), t)));
  const box = h('div', {});
  root.append(box);

  function stepPatient() {
    let mode = patients.length ? 'existing' : 'new';
    const sel = h('select', { class: 'input', id: 'pat' }, patients.map((p) => h('option', { value: p.id }, `${p.id} · ${p.age_band} سنة · ${p.n_sessions} جلسات`)));
    const age = h('select', { class: 'input', id: 'age' }, cfg.age_bands.map((a) => h('option', { value: a }, a)));
    age.value = '18-29';
    const gl = h('input', { type: 'checkbox', id: 'gl' }), consent = h('input', { type: 'checkbox', id: 'consent' });
    const seg = h('div', { class: 'seg' });
    const form = h('div', {});
    const paint = () => {
      seg.replaceChildren(...[['existing', 'مفحوص سابق'], ['new', 'مفحوص جديد']].filter(([k]) => k === 'new' || patients.length).map(([k, l]) => h('button', { 'aria-pressed': String(mode === k), onclick: () => { mode = k; paint(); } }, l)));
      form.replaceChildren(mode === 'existing' ? h('div', { class: 'field' }, h('label', { for: 'pat' }, 'اختر المفحوص'), sel) : h('div', {},
        h('div', { class: 'field' }, h('label', { for: 'age' }, 'الفئة العمرية'), age),
        h('label', { class: 'check', for: 'gl', style: 'margin-bottom:1rem' }, gl, h('span', {}, 'يستخدم نظارة أو عدسات لاصقة')),
        h('label', { class: 'check', for: 'consent' }, consent, h('span', {}, h('b', {}, 'الموافقة على الفحص. '), 'أوافق على تصوير العينين وحفظ الصور في هذه المنصة لأغراض الفحص الأولي والبحث، بلا اسم أو هوية، ويمكن حذفها بطلبي.'))));
    };
    paint();
    const go = h('button', { class: 'btn primary lg', onclick: async () => {
      try {
        let pid = sel.value;
        if (mode === 'new') { if (!consent.checked) return toast('الموافقة على الفحص مطلوبة', true); pid = (await api.createPatient({ age_band: age.value, wears_correction: gl.checked, consent: true })).id; }
        if (window.BasiraBridge?.hasNativeCapture?.()) return stepNative(pid);          // داخل تطبيق الهاتف: التصوير الأصلي (ADR-45)
        session = await api.createSession({ patient_id: pid });
        stepCapture();
      } catch (e) { toast(e.message, true); }
    } }, 'متابعة إلى التصوير', icon('chevron'));
    box.replaceChildren(stepper(1), h('div', { class: 'card', style: 'max-width:640px' }, h('h2', {}, 'بيانات المفحوص'), h('p', { class: 'muted' }, 'لا نحفظ اسماً ولا رقم هوية: يُنشأ رمز مستعار (مثل P-0001).'), patients.length ? seg : null, h('div', { style: 'margin-top:1rem' }, form), go));
  }

  function stepCapture() {
    const step = cfg.exam.steps?.[0];
    const holder = h('div', {});
    box.replaceChildren(stepper(2), h('div', { class: 'grid g2', style: 'align-items:start' },
      h('details', { class: 'card acc-card', open: matchMedia('(min-width: 900px)').matches }, h('summary', {}, h('h2', { style: 'display:inline' }, cfg.exam.title_ar || 'تصوير العينين')), h('p', { class: 'muted' }, step?.instruction_ar || 'أمسك الهاتف قريباً من الوجه حتى تملأ العينان الإطار، وانظر مباشرة إلى العدسة.'),
        h('ol', { class: 'small', style: 'padding-inline-start:1.2rem' }, h('li', {}, 'اجلس في مكان مضيء بلا نافذة خلف المفحوص.'), h('li', {}, 'اترك الفلاش مضاءً، فانعكاسه شرط للقياس.'), h('li', {}, 'اجعل وجهك داخل الإطار مع العينين، وثبّت الهاتف بكلتا اليدين، وانتظر الالتقاط التلقائي.'), h('li', {}, 'المطلوب ' + cfg.required_shots + ' صور مقبولة.'))),
      h('div', {}, holder)));
    cam = mountCamera(holder, { sid: session.id, cfg, onChange: async (ev) => { if (ev === 'finish') await finish(); } });
  }
  // التصوير الأصلي داخل التطبيق: تحكم بالفلاش والتركيز لا يتيحه المتصفح؛ الحزمة تُستورد وتُفحص بنواة المنصة نفسها
  function stepNative(pid) {
    const msg = h('p', { class: 'small muted', 'aria-live': 'polite', style: 'min-height:1.4em' }), out = h('div', {});
    const btn = h('button', { class: 'btn primary lg', onclick: () => start() }, icon('camera'), 'فتح كاميرا التصوير');
    window.__basiraCapture = async (r) => {
      btn.disabled = false;
      if (r.cancelled) { msg.textContent = 'أُلغي التصوير. يمكنك المحاولة من جديد.'; return; }
      if (r.error) { msg.textContent = ''; out.replaceChildren(h('div', { class: 'alert err' }, icon('alert'), h('p', {}, r.error))); return; }
      const ok = (r.results || []).filter((x) => x.eligible).length;
      msg.textContent = `استُلمت ${(r.results || []).length} صور (${ok} صالحة للقرار). يجري التحليل…`;
      try { await api.finalize(r.session_id); location.hash = '#/session/' + r.session_id; } catch (e) { toast(e.message, true); }
    };
    function start() { btn.disabled = true; out.replaceChildren(); msg.textContent = 'تُفتح الكاميرا…'; window.BasiraBridge.startCapture(pid, 'primary_gaze'); }
    box.replaceChildren(stepper(2), h('div', { class: 'card', style: 'max-width:640px' }, h('h2', {}, cfg.exam.title_ar || 'فحص الجفن والحول'),
      h('p', { class: 'muted' }, 'يصوّر شخصٌ آخر عينيك بالكاميرا الخلفية والفلاش. يرشدك التطبيق بالصوت حتى تكتمل الصور المطلوبة، ثم تظهر النتيجة هنا.'),
      h('ol', { class: 'small', style: 'padding-inline-start:1.2rem' }, h('li', {}, 'اجلس في مكان مضيء بلا نافذة خلفك، وانظر مباشرة إلى عدسة الكاميرا.'), h('li', {}, 'اطلب من المصوّر تقريب الهاتف حتى يرضى التطبيق (يظهر ذلك بالمعايير).'), h('li', {}, 'تُلتقط الصور تلقائياً، ويمكنك حذف أي صورة وإعادتها.')),
      btn, msg, out));
  }
  async function finish() {
    try {
      await api.finalize(session.id);
      location.hash = '#/session/' + session.id;
    } catch (e) { toast(e.message, true); }
  }
  (async () => {                                                                  // الفحص الذاتي: لا نموذج مفحوص؛ الملف الشخصي منذ أول تشغيل
    const pid = ctx.profile.id;
    if (window.BasiraBridge?.hasNativeCapture?.()) return stepNative(pid);
    try { session = await api.createSession({ patient_id: pid }); stepCapture(); } catch (e) { toast(e.message, true); }
  })();
  return () => { cam?.destroy(); if (window.__basiraCapture) delete window.__basiraCapture; };
}
