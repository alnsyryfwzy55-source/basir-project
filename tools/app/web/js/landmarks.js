// كشف العينين بمعالم الوجه (MediaPipe Face Landmarker) داخل المتصفح: سريع ولا يحتاج الخادم.
// يُستعمل لـ (1) إرشاد حي دقيق قبل الالتقاط، (2) تقدير دقة الصورة الكاملة، (3) قص حزمة العينين بدقتها الأصلية قبل الفحص.
// إن لم تتوفر المكتبة (vendor/mediapipe) يرجع null ويعمل المسار القديم (فحص الخادم على النصفين).
const P = { R: { c: 468, ring: [469, 470, 471, 472], out: 33, inn: 133, up: 159, lo: 145 }, L: { c: 473, ring: [474, 475, 476, 477], out: 263, inn: 362, up: 386, lo: 374 }, nose: 1 };
let loading = null;

export function loadLandmarker() {
  loading ??= (async () => {
    try {
      const mp = await import('/vendor/mediapipe/vision_bundle.mjs');
      const fs = await mp.FilesetResolver.forVisionTasks('/vendor/mediapipe/wasm');
      const make = async (mode) => {
        for (const delegate of ['GPU', 'CPU']) {
          try { return await mp.FaceLandmarker.createFromOptions(fs, { baseOptions: { modelAssetPath: '/vendor/mediapipe/face_landmarker.task', delegate }, runningMode: mode, numFaces: 1 }); } catch { /* التالي */ }
        }
        return null;
      };
      const video = await make('VIDEO'), image = await make('IMAGE');
      if (!video || !image) return null;
      return { video, image };
    } catch { return null; }
  })();
  return loading;
}

const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

/** يحوّل معالم MediaPipe (نسب 0..1) إلى قياسات بالبكسل لإطار W×H. */
export function metricsOf(lms, W, H) {
  if (!lms) return null;
  const pt = (i) => [lms[i].x * W, lms[i].y * H];
  const eye = (k) => {
    const e = P[k], c = pt(e.c), ring = e.ring.map(pt);
    const diam = (dist(ring[0], ring[2]) + dist(ring[1], ring[3])) / 2;
    const out = pt(e.out), inn = pt(e.inn), up = pt(e.up), lo = pt(e.lo), width = dist(out, inn);
    return { c, diam, out, inn, ear: width > 1e-6 ? dist(up, lo) / width : 0, r: diam / 2 };
  };
  const R = eye('R'), L = eye('L'), nose = pt(P.nose);
  const ipd = dist(R.c, L.c);
  const dr = dist(nose, R.out), dl = dist(nose, L.out);
  let roll = Math.abs((Math.atan2(L.c[1] - R.c[1], L.c[0] - R.c[0]) * 180) / Math.PI);
  roll = Math.min(roll, 180 - roll);
  return { W, H, R, L, ipd, mid: [(R.c[0] + L.c[0]) / 2, (R.c[1] + L.c[1]) / 2], roll, yaw: (dr + dl) > 1e-6 ? Math.abs(dr - dl) / (dr + dl) : 0, ear: Math.max(R.ear, L.ear), irisDiam: (R.diam + L.diam) / 2 };
}

/** حزمة العينين: مركزها منتصف القزحيتين وعرضها width_ipd × المسافة بينهما، تُزحزَح لتبقى داخل الصورة. cut=true إن لم تتسع. */
export function bandBox(m, g) {
  let w = g.crop.width_ipd * m.ipd, hh = g.crop.height_ipd * m.ipd;
  let cut = false;
  if (w > m.W) { w = m.W; cut = true; }
  if (hh > m.H) { hh = m.H; cut = true; }
  const x = Math.min(Math.max(m.mid[0] - w / 2, 0), m.W - w), y = Math.min(Math.max(m.mid[1] - hh / 2, 0), m.H - hh);
  return { x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(hh), cut };
}

/** تقدير دقة الصورة الكاملة (بكسل/ملم) من قطر القزحية في إطار المعاينة. */
export const estimatePpm = (m, g, fullW) => (m.irisDiam / g.iris_diameter_mm) * (fullW / m.W);

/** معايير الإرشاد الحي من القياسات (نفس مفاتيح قائمة المعايير في الصفحة). */
export function liveChecks(m, g, fullW, px) {
  const ppm = estimatePpm(m, g, fullW);
  const lo = g.edge_margin_frac, hi = 1 - g.edge_margin_frac;
  const inside = (e) => [e.out, e.inn].every((p) => p[0] > lo * m.W && p[0] < hi * m.W && p[1] > lo * m.H && p[1] < hi * m.H)
    && e.c[0] - e.r > lo * m.W && e.c[0] + e.r < hi * m.W && e.c[1] - e.r > lo * m.H && e.c[1] + e.r < hi * m.H;
  const checks = {
    eyes: true, distance: ppm >= g.min_px_per_mm_a, centered: inside(m.R) && inside(m.L) && bandBox(m, g).cut === false,
    tilt: m.roll <= g.roll_max_deg && m.yaw <= g.yaw_max, light: px ? px.luma >= g.luma_min && px.luma <= g.luma_max : null,
    open: m.ear >= g.ear_min, glint: px ? px.glint : null,
  };
  const hints = [];
  if (!checks.distance) hints.push(`قرّب الهاتف نحو ${Math.max(5, Math.round(((1 - ppm / g.min_px_per_mm_a) * 100) / 5) * 5)}%`);   // الكثافة تتناسب عكسياً مع المسافة
  if (!checks.centered) hints.push('حرّك الهاتف ليظهر العينان كاملتين داخل الإطار');
  if (m.roll > g.roll_max_deg) hints.push('اعدل ميلان الرأس');
  else if (m.yaw > g.yaw_max) hints.push('واجه الكاميرا مباشرة');
  if (px && px.luma < g.luma_min) hints.push('الإضاءة ضعيفة: زد الإضاءة');
  if (px && px.luma > g.luma_max) hints.push('الإضاءة قوية جداً');
  if (!checks.open) hints.push('افتح عينيك');            // العينان معاً: عين واحدة منخفضة الانفتاح قد تكون تدلياً فلا تُمنع (ADR-46)
  if (px && px.glint === false && checks.open) hints.push('لا ألمح انعكاس الفلاش: شغّل الفلاش');
  return { checks, hints, ppm, ready: hints.length === 0 };
}

/** سطوع منطقة العينين ووجود لمعة الفلاش داخل القزحيتين، من لوحة مصغّرة لحزمة العينين (بدقة معاينة صغيرة وسريعة). */
export function pixelStats(src, m, box, g, scratch) {
  const W = 320, k = W / box.w, Hh = Math.max(2, Math.round(box.h * k));
  const c = scratch || document.createElement('canvas');
  c.width = W; c.height = Hh;
  const ctx = c.getContext('2d', { willReadFrequently: true });
  ctx.drawImage(src, box.x, box.y, box.w, box.h, 0, 0, W, Hh);
  const d = ctx.getImageData(0, 0, W, Hh).data;
  let sum = 0, n = 0;
  for (let i = 0; i < d.length; i += 16) { sum += 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2]; n++; }
  let glints = 0;
  for (const e of [m.R, m.L]) {
    const cx = (e.c[0] - box.x) * k, cy = (e.c[1] - box.y) * k, r = Math.max(2, e.r * k * 0.8);
    let hit = false;
    for (let y = Math.max(0, Math.floor(cy - r)); y <= Math.min(Hh - 1, Math.ceil(cy + r)) && !hit; y++) {
      for (let x = Math.max(0, Math.floor(cx - r)); x <= Math.min(W - 1, Math.ceil(cx + r)); x++) {
        if ((x - cx) ** 2 + (y - cy) ** 2 > r * r) continue;
        const o = (y * W + x) * 4;
        if (Math.min(d[o], d[o + 1], d[o + 2]) >= g.glint_luma) { hit = true; break; }
      }
    }
    if (hit) glints++;
  }
  return { luma: n ? sum / n : 0, glint: glints === 2 };
}

/** يقصّ حزمة العينين من مصدر (ImageBitmap أو canvas أو video) بدقته الأصلية ويعيد Blob JPEG. */
export async function cropBlob(src, box, quality = 0.95) {
  const c = document.createElement('canvas'); c.width = box.w; c.height = box.h;
  c.getContext('2d').drawImage(src, box.x, box.y, box.w, box.h, 0, 0, box.w, box.h);
  return await new Promise((res) => c.toBlob(res, 'image/jpeg', quality));
}
