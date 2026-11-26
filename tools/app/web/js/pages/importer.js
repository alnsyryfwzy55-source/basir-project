import { h, icon, toast, skeleton } from '../ui.js';
import { api } from '../api.js';
import { ctx } from '../main.js';

export default async function (root) {
  const patients = await api.patients();
  const sel = h('select', { class: 'input', id: 'pid' }, patients.map((p) => h('option', { value: p.id }, `${p.id} · ${p.age_band}`)));
  const out = h('div', {});
  const file = h('input', { type: 'file', accept: '.zip,application/zip', hidden: true, onchange: (e) => run(e.target.files[0]) });
  async function run(f) {
    if (!f) return;
    out.replaceChildren(h('div', { class: 'progress' }, h('i')));
    try {
      const r = await api.importPkg(sel.value, f);
      const ok = r.results.filter((x) => x.eligible).length;
      out.replaceChildren(h('div', { class: 'alert info' }, icon('check'), h('div', {}, h('p', {}, `استُوردت ${r.results.length} صور: ${ok} صالحة للقرار، والباقي مرفوض أو للأرشيف.`), h('p', { class: 'small' }, 'أعادت المنصة فحص كل صورة بنفسها ولم تعتمد ما ادّعاه التطبيق.'), h('a', { class: 'btn primary', href: '#/session/' + r.session_id }, 'فتح الجلسة'))));
    } catch (e) { out.replaceChildren(h('div', { class: 'alert err' }, icon('alert'), h('p', {}, e.message))); toast(e.message, true); }
  }
  root.append(h('div', { class: 'grid', style: 'max-width:720px' }, h('h1', {}, 'استيراد حزمة جلسة'),
    h('p', { class: 'muted' }, 'استورد حزمة جلسة (ملف zip) من تطبيق التصوير. تُفحص كل صورة من جديد، وما كان من المعرض أو بدقة أقل يُحفظ للأرشيف ولا يدخل القرار.'),
    patients.length ? h('div', { class: 'card' }, h('div', { class: 'field' }, h('label', { for: 'pid' }, 'المفحوص'), sel),
      h('button', { class: 'btn primary lg', onclick: () => file.click() }, icon('upload'), 'اختيار ملف الحزمة (zip)'), file) : h('div', { class: 'alert warn' }, icon('info'), h('p', {}, 'أنشئ مفحوصاً أولاً من «فحص جديد».')), out));
}
