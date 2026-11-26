// ضبط يدوي لحزمة العينين على صورة لم يجد النظام وجهاً فيها (مثل صور المعرض): مستطيل بنسبة ثابتة يُسحب ويُكبَّر بالإصبع أو الفأرة.
import { h, icon } from './ui.js';

export function cropDialog(bitmap, g, initial) {
  return new Promise((resolve) => {
    const aspect = g.crop.width_ipd / g.crop.height_ipd, W = bitmap.width, H = bitmap.height;
    let w = Math.min(W * 0.8, H * 0.8 * aspect), box = initial ? { ...initial } : { w, h: w / aspect, x: (W - w) / 2, y: (H - w / aspect) / 2 };
    const cv = h('canvas', { class: 'cropcv', width: W, height: H });
    cv.getContext('2d').drawImage(bitmap, 0, 0);
    const rect = h('div', { class: 'croprect' }, h('span', { class: 'cropgrip' }));
    const stage = h('div', { class: 'cropstage' }, cv, rect);
    const place = () => {
      rect.style.left = (box.x / W) * 100 + '%'; rect.style.top = (box.y / H) * 100 + '%'; rect.style.width = (box.w / W) * 100 + '%'; rect.style.height = (box.h / H) * 100 + '%';
    };
    place();
    let drag = null;
    const pt = (e) => { const r = stage.getBoundingClientRect(); return [((e.clientX - r.left) / r.width) * W, ((e.clientY - r.top) / r.height) * H]; };
    const clamp = () => {
      box.w = Math.max(W * 0.15, Math.min(box.w, W, H * aspect)); box.h = box.w / aspect;
      box.x = Math.min(Math.max(box.x, 0), W - box.w); box.y = Math.min(Math.max(box.y, 0), H - box.h);
    };
    stage.addEventListener('pointerdown', (e) => { e.preventDefault(); stage.setPointerCapture(e.pointerId); const [x, y] = pt(e); drag = { grip: e.target.classList.contains('cropgrip'), ox: x - box.x, oy: y - box.y, x0: x, w0: box.w }; });
    stage.addEventListener('pointermove', (e) => {
      if (!drag) return;
      const [x, y] = pt(e);
      if (drag.grip) box.w = drag.w0 + (x - drag.x0);
      else { box.x = x - drag.ox; box.y = y - drag.oy; }
      clamp(); place();
    });
    const end = () => { drag = null; };
    stage.addEventListener('pointerup', end); stage.addEventListener('pointercancel', end);
    const done = (v) => { ov.remove(); resolve(v); };
    const ov = h('div', { class: 'overlay', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'ضبط منطقة العينين' },
      h('div', { class: 'card', style: 'max-width:760px;width:100%' }, h('h3', {}, 'حدّد منطقة العينين'),
        h('p', { class: 'small muted' }, 'اسحب المستطيل ليحيط بالعينين معاً، وكبّره من المقبض في زاويته. كلما كانت العينان أكبر في المستطيل كانت النتيجة أدق.'),
        stage, h('div', { class: 'row', style: 'justify-content:flex-end;margin-top:.8rem' },
          h('button', { class: 'btn', onclick: () => done(null) }, 'تخطّي هذه الصورة'),
          h('button', { class: 'btn primary', onclick: () => done({ x: Math.round(box.x), y: Math.round(box.y), w: Math.round(box.w), h: Math.round(box.h) }) }, icon('check'), 'قص ومتابعة'))));
    document.body.append(ov);
  });
}
