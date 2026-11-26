import { h, icon, fmtDate, LEVEL, levelChip, toast, confirmBox, lightbox, skeleton, evidenceLine } from '../ui.js';
import { api, fileUrl } from '../api.js';
import { ctx } from '../main.js';
import { mrdChart, devChart, qualityChart, rednessChart } from '../charts.js';

const REV = { agree: 'يتفق مع نتيجة النظام', disagree: 'يخالف نتيجة النظام' };
const FINAL = { ok: 'لا مؤشر', refer: 'إحالة', unsure: 'غير حاسم' };

export default async function (root, [sid]) {
  let timer = null, dead = false, curTab = 'all';
  root.append(skeleton(4));
  async function load() {
    const s = await api.session(sid);
    if (dead) return;
    draw(s);
    if (s.status === 'analyzing') timer = setTimeout(load, 1200);
  }
  function draw(s) {
    const r = s.result, lv = r?.overall?.level;
    const pr = h('div', { class: 'grid' },
      h('div', { class: 'row between' },
        h('div', {}, h('h1', { style: 'margin:0' }, `جلسة ${s.patient_id}`), h('div', { class: 'small muted' }, fmtDate(s.created), ' · ', h('span', { dir: 'ltr' }, s.id), s.source === 'package' ? ' · حزمة مستوردة' : '', s.patient ? ` · ${s.patient.age_band} سنة` : '')),
        h('div', { class: 'row noprint' }, r ? h('a', { class: 'btn', href: '#/report/' + sid }, icon('file'), 'تقرير PDF') : null,
          h('button', { class: 'btn danger', onclick: async () => { if (await confirmBox('حذف الجلسة', 'تُحذف الصور والنتيجة نهائياً، ويبقى في السجل العام أن جلسة حُذفت.', 'حذف')) { await api.deleteSession(sid); toast('تم الحذف'); location.hash = '#/sessions'; } } }, icon('trash'), 'حذف'))));
    const blocks = [pr];
    if (s.status === 'analyzing') blocks.push(h('div', { class: 'card' }, h('h3', {}, 'جارٍ تحليل الصور…'), h('p', { class: 'muted' }, 'تُقاس كل صورة مقبولة ثم تُجمع النتائج.'), h('div', { class: 'progress' }, h('i'))));
    else if (s.status === 'capturing') blocks.push(h('div', { class: 'alert warn' }, icon('alert'), h('div', {}, h('p', {}, 'هذه الجلسة لم تكتمل. ', s.eligible_count ? `فيها ${s.eligible_count} صور صالحة.` : 'لا صور صالحة بعد.'),
      s.shots.length ? h('button', { class: 'btn primary', style: 'margin-top:.6rem', onclick: async () => { await api.finalize(sid); load(); } }, 'تحليل ما التُقط الآن') : null)));
    else if (s.status === 'error') blocks.push(h('div', { class: 'alert err' }, icon('alert'), h('div', {}, h('p', {}, s.error || 'تعذّر التحليل.'), h('button', { class: 'btn', onclick: async () => { await api.finalize(sid); load(); } }, 'إعادة المحاولة'))));
    if (r) {
      blocks.push(h('div', { class: 'result lv-' + lv }, h('div', { class: 'big' }, icon(LEVEL[lv].icon)), h('div', {}, h('h2', {}, r.overall.title), h('p', {}, r.overall.message))));
      blocks.push(diseaseTabs(s, r));
    }
    blocks.push(h('div', { class: 'card' }, h('h3', {}, `الصور (${s.shots.length})`), photos(s)));
    if (r) {
      blocks.push(reviewCard(s));
      blocks.push(h('div', { class: 'card flat' }, h('h3', {}, 'التتبع والإصدارات'),
        h('div', { class: 'small muted' }, `صور صالحة دخلت القرار: ${r.n_valid} من ${r.n_total}. `, Object.entries(r.rejected_reasons).length ? 'أسباب الرفض: ' + Object.entries(r.rejected_reasons).map(([k, n]) => `${ctx.config.reasons_ar[k] || k} (${n})`).join('، ') : ''),
        r.excluded.length ? h('div', { class: 'small muted' }, 'استُبعد من القرار: ', r.excluded.map((x) => `صورة ${x.id} (${x.why})`).join('، ')) : null,
        h('p', { class: 'small muted' }, r.scale_note),
        h('div', { class: 'row small', dir: 'ltr', style: 'justify-content:flex-start' }, Object.entries(r.versions).map(([k, v]) => h('span', { class: 'chip' }, `${k}: ${v}`))),
        h('p', { class: 'small', style: 'margin-top:.7rem' }, r.disclaimer)));
    }
    blocks.push(auditCard());
    root.replaceChildren(h('div', { class: 'grid' }, blocks));
  }
  function itemRow(it) {
    const votes = it.details?.votes;
    return h('div', { class: 'item' }, h('div', { class: 'dot lv-' + it.level }, icon(LEVEL[it.level].icon)),
      h('div', {}, h('div', { class: 'row between' }, h('b', {}, it.title), levelChip(it.level)), it.value ? h('div', { class: 'val' }, it.value) : null, h('div', { class: 'small' }, it.message), evidenceLine(it.evidence),
        votes ? h('div', { class: 'tiny muted' }, `أصوات الصور: لا مؤشر ${votes.ok} · غير حاسم ${votes.unsure} · إحالة ${votes.refer}`) : null,
        it.details?.reasons?.length ? h('details', { class: 'tiny muted' }, h('summary', {}, 'السبب التقني'), h('div', { dir: 'ltr', style: 'text-align:left' }, it.details.reasons.join('; '))) : null));
  }
  function vizCard(s, r, initial = 'overlay') {
    const rep = r.representative_shot, V = r.visuals || {};
    const modes = [['overlay', 'القياسات', 'حدود القزحية (أخضر)، انعكاس الفلاش (أحمر)، ارتفاع الجفن (أصفر).']];
    if (V.seg) modes.push(['seg', 'التقسيم', 'ما يراه النموذج: القزحية (أزرق)، بياض العين (أصفر)، الجفنان (أحمر).']);
    if (V.red) modes.push(['red', 'خريطة الاحمرار', 'ألوان دافئة (أصفر وأحمر) = احمرار أعلى في بياض العين، والأزرق = بياض صافٍ.']);
    if (V.conf) modes.push(['conf', 'خريطة الثقة', 'خريطة حرارية لثقة النموذج: الأحمر والأصفر مناطق أقل ثقة، والأزرق الداكن ثقة عالية.']);
    const img = h('img', { class: 'overlayimg', src: fileUrl(sid, 'overlay', rep), alt: 'الصورة الممثلة', onerror: () => card.remove(), onclick: () => lightbox(img.src) });
    const cap = h('p', { class: 'small muted', style: 'margin:.5rem 0' }), legend = h('div', {});
    const tabs = h('div', { class: 'seg viz-tabs', role: 'group', 'aria-label': 'عرض الصورة' });
    const show = (k) => {
      const m = modes.find((x) => x[0] === k); img.src = fileUrl(sid, k, rep); cap.textContent = m[2];
      tabs.querySelectorAll('button').forEach((b, i) => b.setAttribute('aria-pressed', String(modes[i][0] === k)));
      legend.replaceChildren(...(k === 'conf' || k === 'red' ? [h('div', { class: 'legend-bar' }), h('div', { class: 'row between tiny muted' }, h('span', {}, k === 'red' ? 'احمرار منخفض' : 'ثقة عالية'), h('span', {}, k === 'red' ? 'احمرار مرتفع' : 'ثقة منخفضة'))] : []));
    };
    modes.forEach(([k, l]) => tabs.append(h('button', { 'aria-pressed': String(k === 'overlay'), onclick: () => show(k) }, l)));
    const ser = (r.series || []).find((x) => String(x.shot_id) === String(rep)), mrd = (k) => (ser?.mrd1?.[k] != null ? ` · ارتفاع الجفن ${ser.mrd1[k].toFixed(1)} ملم` : '') + (ser?.fissure?.[k] != null ? ` · شق الجفن ${ser.fissure[k].toFixed(1)} ملم` : '') + (ser?.redness?.[k] != null ? ` · مؤشر الاحمرار ${ser.redness[k].toFixed(1)}` : '');
    const crops = [['crop_od', 'العين اليمنى', 'OD'], ['crop_os', 'العين اليسرى', 'OS']].filter(([k]) => V[k]).map(([k, l, c]) => h('figure', {}, h('img', { src: fileUrl(sid, k, rep), alt: l, onclick: (e) => lightbox(e.target.src) }), h('figcaption', {}, l + mrd(c))));
    const card = h('div', { class: 'card' }, h('h3', {}, 'الصورة الممثلة'), tabs, img, cap, legend, crops.length ? h('div', { class: 'eyecrops', style: 'margin-top:.8rem' }, crops) : null);
    show(modes.some((m) => m[0] === initial) ? initial : 'overlay');
    return card;
  }
  // تبويب لكل مرض: بند النتيجة + الرسم والصورة الخاصة به (نظرة عامة تجمعها كلها)
  const CHART_OF = { ptosis: 'mrd', lidheight: 'mrd', tropia: 'dev', redness: 'red' };
  const VIZ_OF = { redness: 'red' };
  const NOTE_OF = { ptosis: 'ارتفاع الجفن العلوي عن انعكاس الفلاش لكل صورة وعين.', lidheight: 'تغطية الجفن للقزحية؛ تُراجع إن ارتفع الجفن إلى حافة القزحية أو فوقها.', tropia: 'الانحراف الأفقي والرأسي بدرجات المنشور، يُقارن بحدّ المراجعة مع عدم اليقين.', redness: 'مؤشر احمرار بياض العين لكل عين ومقارنة العينين.' };
  function chartOf(kind, r) {
    const th = r.thresholds || {};
    const box = (title, sub, chart) => h('div', { class: 'card flat' }, h('h3', { style: 'margin:0' }, title), h('div', { class: 'tiny muted', style: 'margin-bottom:.4rem' }, sub), chart);
    if (kind === 'mrd') return box('ارتفاع الجفن العلوي', 'لكل صورة وعين، مع حد المراجعة', mrdChart(r.series, th));
    if (kind === 'dev') return box('انحراف العينين', 'أفقي ورأسي بدرجات المنشور مع عدم اليقين', devChart(r.series, th));
    if (kind === 'red') return box('احمرار بياض العين', 'مؤشر الاحمرار لكل عين مع الحدود', rednessChart(r.series, th));
    return box('دقة الصور', 'بكسل لكل ملم مقابل المطلوب', qualityChart(r.series, th));
  }
  function diseaseTabs(s, r) {
    const tabs = [['all', 'نظرة عامة', null], ...r.items.map((it) => [it.key, it.title, it.level])];
    if (!tabs.some((t) => t[0] === curTab)) curTab = 'all';
    const bar = h('div', { class: 'dtabs', role: 'tablist', 'aria-label': 'الفحوص' });
    const panel = h('div', { class: 'dpanel', role: 'tabpanel' });
    const paint = () => {
      bar.replaceChildren(...tabs.map(([k, l, lvl]) => h('button', { role: 'tab', 'aria-selected': String(k === curTab), class: 'dtab', onclick: () => { curTab = k; paint(); } },
        lvl ? h('i', { class: 'dd lv-' + lvl }) : null, l)));
      if (curTab === 'all') {
        panel.replaceChildren(h('div', { class: 'card' }, h('h3', {}, 'تفاصيل الفحوص'), r.items.length ? r.items.map(itemRow) : h('p', { class: 'muted' }, 'لا قياسات: عدد الصور الصالحة غير كافٍ.'),
          r.notes.length ? h('div', { class: 'alert warn', style: 'margin-top:.8rem' }, icon('info'), h('p', {}, r.notes.join(' '))) : null),
        ...(r.representative_shot ? [vizCard(s, r)] : []), ...(r.series?.length ? [chartOf('quality', r)] : []));
        return;
      }
      const it = r.items.find((x) => x.key === curTab);
      const parts = [h('div', { class: 'card' }, h('h3', {}, it.title), itemRow(it), NOTE_OF[it.key] ? h('p', { class: 'small muted', style: 'margin:.6rem 0 0' }, NOTE_OF[it.key]) : null)];
      if (r.series?.length && CHART_OF[it.key]) parts.push(chartOf(CHART_OF[it.key], r));
      if (r.representative_shot && (CHART_OF[it.key] || it.key === 'anisocoria')) parts.push(vizCard(s, r, VIZ_OF[it.key] || 'overlay'));
      panel.replaceChildren(...parts);
    };
    paint();
    setTimeout(() => bar.querySelector('[aria-selected="true"]')?.scrollIntoView({ inline: 'center', block: 'nearest' }), 0);
    return h('div', { class: 'grid' }, bar, panel);
  }
  function chartsCard(r) {
    const th = r.thresholds || {};
    const box = (title, sub, chart) => h('div', { class: 'card flat' }, h('h3', { style: 'margin:0' }, title), h('div', { class: 'tiny muted', style: 'margin-bottom:.4rem' }, sub), chart);
    return h('div', { class: 'card' }, h('h3', {}, 'رسوم توضيحية للجلسة'), h('div', { class: 'grid g2' },
      box('ارتفاع الجفن العلوي', 'لكل صورة وعين، مع حد المراجعة', mrdChart(r.series, th)),
      box('انحراف العينين', 'أفقي ورأسي بدرجات المنشور مع عدم اليقين', devChart(r.series, th)),
      box('احمرار بياض العين', 'مؤشر الاحمرار لكل عين مع الحدود', rednessChart(r.series, th)),
      box('دقة الصور', 'بكسل لكل ملم مقابل المطلوب', qualityChart(r.series, th))));
  }
  function photos(s) {
    if (!s.shots.length) return h('p', { class: 'muted' }, 'لا صور.');
    return h('div', { class: 'photos' }, s.shots.map((x) => h('div', { class: 'photo' },
      x.file ? h('img', { src: fileUrl(sid, 'thumb', x.id), alt: 'صورة ' + x.id, loading: 'lazy', onclick: () => lightbox(fileUrl(sid, 'shot', x.id)) }) : h('div', { style: 'aspect-ratio:4/3' }),
      h('div', {}, x.accepted ? h('span', { class: 'chip ' + (x.eligible ? 'ok' : 'unsure') }, x.eligible ? 'تدخل القرار' : 'أرشيف') : h('span', { class: 'chip refer' }, 'مرفوضة'),
        h('div', { class: 'tiny muted' }, x.accepted ? `${x.metrics.px_per_mm ? x.metrics.px_per_mm.toFixed(1) : '—'} بكسل/ملم · ${x.source}` : x.reasons.map((r) => ctx.config.reasons_ar[r] || r).join('، '))))));
  }
  function reviewCard(s) {
    const cur = s.review;
    const verdict = h('div', { class: 'seg', role: 'group', 'aria-label': 'رأي الفاحص' }), final = h('div', { class: 'seg', role: 'group', 'aria-label': 'التقدير النهائي' });
    let v = cur?.verdict || null, f = cur?.final || null;
    const paint = () => {
      verdict.replaceChildren(...Object.entries(REV).map(([k, l]) => h('button', { 'aria-pressed': String(v === k), onclick: () => { v = k; paint(); } }, l)));
      final.replaceChildren(...Object.entries(FINAL).map(([k, l]) => h('button', { 'aria-pressed': String(f === k), onclick: () => { f = f === k ? null : k; paint(); } }, l)));
    };
    paint();
    const note = h('textarea', { class: 'input', id: 'note', placeholder: 'ملاحظات الفاحص (اختياري)' }, cur?.note || ''), name = h('input', { class: 'input', id: 'examiner', placeholder: 'اسم الفاحص أو رمزه (اختياري)', value: cur?.examiner || '' });
    return h('div', { class: 'card noprint' }, h('h3', {}, 'مراجعة الفاحص'), h('p', { class: 'small muted' }, 'رأيك يُسجَّل منفصلاً ولا يغيّر قرار النظام، ويدخل في إحصاءات الاتفاق.'),
      cur ? h('div', { class: 'alert info', style: 'margin-bottom:1rem' }, icon('check'), h('p', {}, 'سُجّلت مراجعة: ', REV[cur.verdict], cur.final ? ` · تقديرك: ${FINAL[cur.final]}` : '')) : null,
      h('div', { class: 'field' }, h('span', { class: 'label' }, 'رأيك في نتيجة النظام'), verdict), h('div', { class: 'field' }, h('span', { class: 'label' }, 'تقديرك النهائي'), final),
      h('div', { class: 'field' }, h('label', { for: 'note' }, 'ملاحظة'), note), h('div', { class: 'field' }, h('label', { for: 'examiner' }, 'الفاحص'), name),
      h('button', { class: 'btn primary', onclick: async () => { if (!v) return toast('اختر رأيك أولاً', true); try { await api.review(sid, { verdict: v, final: f, note: note.value, examiner: name.value }); toast('سُجّلت المراجعة'); load(); } catch (e) { toast(e.message, true); } } }, 'حفظ المراجعة'));
  }
  function auditCard() {
    const body = h('div', {}), d = h('details', { class: 'acc noprint', ontoggle: async () => { if (!d.open || body.dataset.done) return; body.dataset.done = 1; try { const a = await api.audit(sid); body.replaceChildren(h('div', { class: 'alert ' + (a.intact ? 'info' : 'err'), style: 'margin-bottom:.7rem' }, icon(a.intact ? 'shield' : 'alert'), h('p', {}, a.intact ? 'سلسلة البصمات سليمة: لا تعديل أو حذف في وسط السجل.' : 'تحذير: السجل مكسور، وقد عُدّل.')),
      h('div', { class: 'tablewrap' }, h('table', { class: 't' }, h('thead', {}, h('tr', {}, ['#', 'الوقت', 'الفاعل', 'الحدث', 'التفاصيل'].map((x) => h('th', {}, x)))), h('tbody', {}, a.entries.map((e) => h('tr', {}, h('td', {}, e.seq), h('td', { dir: 'ltr' }, e.ts.replace('T', ' ').slice(0, 19)), h('td', {}, e.actor), h('td', { dir: 'ltr' }, e.event), h('td', { dir: 'ltr', class: 'tiny' }, JSON.stringify(e.detail)))))))); } catch (e) { body.textContent = e.message; } } },
      h('summary', {}, icon('clock'), 'سجل التدقيق (FR-20)'), h('div', { class: 'body' }, body));
    return d;
  }
  await load();
  return () => { dead = true; clearTimeout(timer); };
}
