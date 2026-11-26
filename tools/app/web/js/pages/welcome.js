// أول تشغيل: ما هذا التطبيق، خصوصيتك، حدوده، ثم موافقة واحدة (ملف مفحوص تلقائي بلا اسم). بعدها لا أسئلة قبل أي فحص.
import { h, icon, toast } from '../ui.js';
import { api } from '../api.js';
import { ctx } from '../main.js';
import { BRAND } from '../brand.js';

export default async function (root) {
  const age = h('select', { class: 'input', id: 'age', 'aria-label': 'الفئة العمرية' }, ctx.config.age_bands.map((a) => h('option', { value: a }, a + ' سنة')));
  age.value = '30-49';
  const gl = h('input', { type: 'checkbox', id: 'gl' }), consent = h('input', { type: 'checkbox', id: 'consent' });
  const go = h('button', { class: 'bigbtn', onclick: async () => {
    if (!consent.checked) return toast('وافق على الاستخدام للمتابعة', true);
    go.disabled = true;
    try { ctx.profile = await api.createPatient({ age_band: age.value, wears_correction: gl.checked, consent: true }); location.hash = '#/'; }
    catch (e) { toast(e.message, true); go.disabled = false; }
  } }, icon('chevron'), 'ابدأ');
  const sec = (t, body) => h('div', { class: 'isec' }, h('h3', {}, t), body);
  root.append(h('div', { class: 'exam' },
    h('div', { style: 'text-align:center;padding-top:.5rem' }, h('img', { src: '/static/icon.svg', alt: '', width: 84, height: 84 }), h('h1', { style: 'margin:.4rem 0 0' }, BRAND.name), h('p', { class: 'muted' }, BRAND.tagline)),
    sec('ماذا تفعل بصير؟', h('p', {}, 'فحوص أولية سريعة للعينين على هاتفك: شبكة أمسلر، رؤية الألوان، حدة البصر القريبة، قصر النظر، والجفون والحول بمساعدة شخص آخر.')),
    sec('خصوصيتك', h('p', {}, 'لا اسم ولا رقم هوية. الصور والنتائج تبقى على هذا الهاتف وحده، وتحذفها متى شئت.')),
    sec('حدودها', h('p', {}, 'أداة مساعدة للفحص الأولي ونتائجها تقريبية، ولا تغني عن فحص الطبيب.')),
    h('div', { class: 'isec' }, h('div', { class: 'field' }, h('label', { for: 'age' }, 'فئتك العمرية'), age),
      h('label', { class: 'check', for: 'gl', style: 'margin:.4rem 0' }, gl, h('span', {}, 'أستعمل نظارة أو عدسات لاصقة')),
      h('label', { class: 'check', for: 'consent' }, consent, h('span', {}, h('b', {}, 'أوافق '), 'على حفظ نتائجي وصوري على هذا الهاتف لأغراض الفحص الأولي.'))),
    h('div', { class: 'cta' }, go)));
}
