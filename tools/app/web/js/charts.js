// رسوم بيانية SVG بلا مكتبات. الألوان من متغيرات CSS فتتبع المظهر الفاتح والداكن. الأرقام والنصوص عربية.
const NS = 'http://www.w3.org/2000/svg';
const el = (tag, attrs = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v); kids.forEach((k2) => e.append(k2)); return e; };
const txt = (s, attrs) => { const e = el('text', { class: 'c-txt', ...attrs }); e.textContent = s; return e; };
const svg = (w, h, label) => el('svg', { viewBox: `0 0 ${w} ${h}`, class: 'chart', role: 'img', 'aria-label': label, preserveAspectRatio: 'xMidYMid meet' });
const f1 = (n) => (Math.round(n * 10) / 10).toString();
const scale = (d0, d1, r0, r1) => (v) => r0 + ((v - d0) / (d1 - d0)) * (r1 - r0);

export function mrdChart(series, thr = {}) {
  const rows = series.filter((s) => s.mrd1);
  const W = 360, H = 210, L = 34, R = 10, T = 18, B = 34, s = svg(W, H, 'ارتفاع الجفن العلوي لكل صورة');
  if (!rows.length) return s;
  const max = Math.max(6, ...rows.flatMap((r) => [r.mrd1.OD, r.mrd1.OS].filter((v) => v != null)).map((v) => v + 1));
  const y = scale(0, max, H - B, T), bw = Math.min(26, (W - L - R) / rows.length / 2.6), gw = (W - L - R) / rows.length;
  for (let v = 0; v <= max; v += 2) { s.append(el('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'c-grid' }), txt(String(v), { x: L - 6, y: y(v) + 4, 'text-anchor': 'end' })); }
  if (thr.mrd1_refer_mm != null) { s.append(el('line', { x1: L, x2: W - R, y1: y(thr.mrd1_refer_mm), y2: y(thr.mrd1_refer_mm), class: 'c-thr' }), txt(`حد المراجعة ${f1(thr.mrd1_refer_mm)} ملم`, { x: W - R, y: y(thr.mrd1_refer_mm) - 4, 'text-anchor': 'end', class: 'c-txt c-thrt' })); }
  rows.forEach((r, i) => {
    const cx = L + gw * (i + 0.5);
    [['OD', -bw / 2 - 1, 'c-od'], ['OS', bw / 2 + 1, 'c-os']].forEach(([k, dx, cls]) => {
      const v = r.mrd1[k]; if (v == null) return;
      s.append(el('rect', { x: cx + dx - bw / 2, y: y(v), width: bw, height: Math.max(0, y(0) - y(v)), rx: 3, class: cls }));
      const u = r.mrd1_u?.[k]; if (u) s.append(el('line', { x1: cx + dx, x2: cx + dx, y1: y(v - u), y2: y(v + u), class: 'c-err' }));
      s.append(txt(f1(v), { x: cx + dx, y: y(v) - 5 - (u ? (y(v) - y(v + u)) : 0), 'text-anchor': 'middle', class: 'c-txt c-val' }));
    });
    s.append(txt(`ص${i + 1}`, { x: cx, y: H - 14, 'text-anchor': 'middle' }));
  });
  s.append(txt('ملم', { x: 4, y: 12 }), el('rect', { x: W - 96, y: H - 12, width: 9, height: 9, rx: 2, class: 'c-od' }), txt('اليمنى', { x: W - 84, y: H - 4 }), el('rect', { x: W - 44, y: H - 12, width: 9, height: 9, rx: 2, class: 'c-os' }), txt('اليسرى', { x: W - 32, y: H - 4 }));
  return s;
}

export function devChart(series, thr = {}) {
  const rows = series.filter((s) => s.h_pd != null || s.v_pd != null);
  const W = 360, H = 210, L = 58, R = 12, T = 18, B = 40, s = svg(W, H, 'انحراف العينين لكل صورة بدرجات المنشور');
  if (!rows.length) return s;
  const lim = Math.max(16, (thr.tropia_refer_pd || 8) * 2);
  const x = scale(-lim, lim, L, W - R), yH = T + 36, yV = T + 104;
  [['أفقي', yH], ['رأسي', yV]].forEach(([n, yy]) => {
    s.append(el('line', { x1: L, x2: W - R, y1: yy, y2: yy, class: 'c-grid' }), txt(n, { x: L - 8, y: yy + 4, 'text-anchor': 'end' }));
  });
  s.append(el('line', { x1: x(0), x2: x(0), y1: T, y2: H - B, class: 'c-zero' }));
  const t = thr.tropia_refer_pd;
  if (t != null) [-t, t].forEach((v) => s.append(el('line', { x1: x(v), x2: x(v), y1: T, y2: H - B, class: 'c-thr' })));
  if (t != null) s.append(txt(`±${f1(t)} Δ`, { x: x(t), y: T - 4, 'text-anchor': 'middle', class: 'c-txt c-thrt' }));
  rows.forEach((r, i) => {
    const off = (i - (rows.length - 1) / 2) * 11;
    [['h_pd', 'h_u', yH], ['v_pd', 'v_u', yV]].forEach(([k, ku, yy]) => {
      const v = r[k]; if (v == null) return; const u = r[ku] || 0;
      s.append(el('line', { x1: x(v - u), x2: x(v + u), y1: yy + off, y2: yy + off, class: 'c-err' }), el('circle', { cx: x(v), cy: yy + off, r: 4, class: 'c-od' }));
    });
  });
  [-lim, -lim / 2, 0, lim / 2, lim].forEach((v) => s.append(txt(f1(v), { x: x(v), y: H - 22, 'text-anchor': 'middle' })));
  s.append(txt('درجة منشور (Δ) ± عدم اليقين', { x: (L + W - R) / 2, y: H - 6, 'text-anchor': 'middle' }));
  return s;
}

export function qualityChart(series, thr = {}) {
  const W = 360, H = 210, L = 34, R = 10, T = 18, B = 34, s = svg(W, H, 'دقة الصور بكسل لكل ملم');
  if (!series.length) return s;
  const max = Math.max(30, (thr.min_px_per_mm || 20) * 1.5, ...series.map((r) => r.px_per_mm || 0));
  const y = scale(0, max, H - B, T), gw = (W - L - R) / series.length, bw = Math.min(34, gw * 0.55);
  for (let v = 0; v <= max; v += 10) s.append(el('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'c-grid' }), txt(String(v), { x: L - 6, y: y(v) + 4, 'text-anchor': 'end' }));
  const m = thr.min_px_per_mm || 20;
  s.append(el('line', { x1: L, x2: W - R, y1: y(m), y2: y(m), class: 'c-ok' }), txt(`المطلوب ${m}`, { x: W - R, y: y(m) - 4, 'text-anchor': 'end', class: 'c-txt c-okt' }));
  series.forEach((r, i) => {
    const cx = L + gw * (i + 0.5), v = r.px_per_mm || 0;
    s.append(el('rect', { x: cx - bw / 2, y: y(v), width: bw, height: Math.max(0, y(0) - y(v)), rx: 3, class: v >= m ? 'c-os' : 'c-warn' }), txt(String(Math.round(v)), { x: cx, y: y(v) - 5, 'text-anchor': 'middle', class: 'c-txt c-val' }), txt(`ص${i + 1}`, { x: cx, y: H - 14, 'text-anchor': 'middle' }));
  });
  s.append(txt('بكسل/ملم', { x: 4, y: 12 }));
  return s;
}

export function donut(levels) {
  const tot = levels.ok + levels.refer + levels.unsure, W = 170, C = W / 2, r = 58, sw = 22, s = svg(W, W, 'توزيع النتائج');
  s.append(el('circle', { cx: C, cy: C, r, fill: 'none', 'stroke-width': sw, class: 'c-grid2' }));
  if (!tot) { s.append(txt('—', { x: C, y: C + 6, 'text-anchor': 'middle', class: 'c-big' })); return s; }
  let acc = 0; const circ = 2 * Math.PI * r;
  [['ok', 'c-ok2'], ['unsure', 'c-warn2'], ['refer', 'c-refer2']].forEach(([k, cls]) => {
    const n = levels[k]; if (!n) return; const len = (n / tot) * circ;
    s.append(el('circle', { cx: C, cy: C, r, fill: 'none', 'stroke-width': sw, class: cls, 'stroke-dasharray': `${len} ${circ - len}`, 'stroke-dashoffset': String(-acc), transform: `rotate(-90 ${C} ${C})` })); acc += len;
  });
  s.append(txt(String(tot), { x: C, y: C + 4, 'text-anchor': 'middle', class: 'c-big' }), txt('جلسة', { x: C, y: C + 22, 'text-anchor': 'middle' }));
  return s;
}

export function dayBars(byDay, days = 14) {
  const W = 360, H = 150, L = 8, R = 8, T = 14, B = 26, s = svg(W, H, 'الجلسات في آخر أسبوعين');
  const map = Object.fromEntries(byDay.map((d) => [d.day, d.n])), list = [];
  for (let i = days - 1; i >= 0; i--) { const d = new Date(Date.now() - i * 86400000); const key = new Intl.DateTimeFormat('sv-SE').format(d); list.push([key, map[key] || 0, d]); }
  const max = Math.max(3, ...list.map((l) => l[1])), y = scale(0, max, H - B, T), gw = (W - L - R) / days, bw = gw * 0.62;
  s.append(el('line', { x1: L, x2: W - R, y1: H - B, y2: H - B, class: 'c-grid' }));
  list.forEach(([, n, d], i) => {
    const cx = L + gw * (i + 0.5);
    s.append(el('rect', { x: cx - bw / 2, y: n ? y(n) : H - B - 2, width: bw, height: n ? y(0) - y(n) : 2, rx: 3, class: n ? 'c-od' : 'c-grid2' }));
    if (n) s.append(txt(String(n), { x: cx, y: y(n) - 4, 'text-anchor': 'middle', class: 'c-txt c-val' }));
    if (i % 3 === 0 || i === days - 1) s.append(txt(String(d.getDate()), { x: cx, y: H - 9, 'text-anchor': 'middle' }));
  });
  return s;
}

export function rednessChart(series, thr = {}) {
  const rows = series.filter((s) => s.redness);
  const W = 360, H = 210, L = 34, R = 10, T = 18, B = 34, s = svg(W, H, 'مؤشر احمرار بياض العين لكل صورة');
  if (!rows.length) return s;
  const max = Math.max(12, (thr.redness_refer || 9.5) + 2, ...rows.flatMap((r) => [r.redness.OD, r.redness.OS].filter((v) => v != null)).map((v) => v + 1));
  const y = scale(0, max, H - B, T), bw = Math.min(26, (W - L - R) / rows.length / 2.6), gw = (W - L - R) / rows.length;
  for (let v = 0; v <= max; v += 3) { s.append(el('line', { x1: L, x2: W - R, y1: y(v), y2: y(v), class: 'c-grid' }), txt(String(v), { x: L - 6, y: y(v) + 4, 'text-anchor': 'end' })); }
  if (thr.redness_unsure != null) s.append(el('line', { x1: L, x2: W - R, y1: y(thr.redness_unsure), y2: y(thr.redness_unsure), class: 'c-ok' }), txt('غير حاسم', { x: W - R, y: y(thr.redness_unsure) - 4, 'text-anchor': 'end', class: 'c-txt c-okt' }));
  if (thr.redness_refer != null) s.append(el('line', { x1: L, x2: W - R, y1: y(thr.redness_refer), y2: y(thr.redness_refer), class: 'c-thr' }), txt('مراجعة الطبيب', { x: W - R, y: y(thr.redness_refer) - 4, 'text-anchor': 'end', class: 'c-txt c-thrt' }));
  rows.forEach((r, i) => {
    const cx = L + gw * (i + 0.5);
    [['OD', -bw / 2 - 1, 'c-od'], ['OS', bw / 2 + 1, 'c-os']].forEach(([k, dx, cls]) => {
      const v = r.redness[k]; if (v == null) return;
      s.append(el('rect', { x: cx + dx - bw / 2, y: y(v), width: bw, height: Math.max(0, y(0) - y(v)), rx: 3, class: cls }), txt(f1(v), { x: cx + dx, y: y(v) - 5, 'text-anchor': 'middle', class: 'c-txt c-val' }));
    });
    s.append(txt(`ص${i + 1}`, { x: cx, y: H - 14, 'text-anchor': 'middle' }));
  });
  s.append(txt('مؤشر', { x: 4, y: 12 }), el('rect', { x: W - 96, y: H - 12, width: 9, height: 9, rx: 2, class: 'c-od' }), txt('اليمنى', { x: W - 84, y: H - 4 }), el('rect', { x: W - 44, y: H - 12, width: 9, height: 9, rx: 2, class: 'c-os' }), txt('اليسرى', { x: W - 32, y: H - 4 }));
  return s;
}
