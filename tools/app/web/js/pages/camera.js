// الكاميرا المدمجة (وظائف تطبيق التصوير داخل المنصة): كاميرا خلفية/أمامية، قائمة معايير حية، التقاط تلقائي، إرشاد صوتي،
// رفع متعدد دفعة واحدة وبالتوازي، سحب وإفلات، وفحص كل صورة على الخادم بالنموذج نفسه.
import { h, icon, toast, lightbox } from '../ui.js';
import { api, fileUrl } from '../api.js';
import { readExif } from '../exif.js';
import { loadLandmarker, metricsOf, bandBox, liveChecks, pixelStats, cropBlob } from '../landmarks.js';
import { cropDialog } from '../cropdialog.js';

const NS = 'http://www.w3.org/2000/svg';
const CHECKS = [['eyes', 'العينان ظاهرتان'], ['distance', 'القرب (الدقة)'], ['centered', 'داخل الإطار'], ['tilt', 'الاستقامة'], ['light', 'الإضاءة'], ['open', 'العينان مفتوحتان'], ['glint', 'لمعة الفلاش']];

export function mountCamera(root, { sid, cfg, onChange }) {
  const S = { stream: null, track: null, ic: null, caps: {}, photoCaps: null, facing: 'back', torch: false, focusLocked: false, shots: [], capturing: false, pending: 0, auto: true, voice: false,
              lm: null, scratch: null, streak: 0, ready: false, dead: false, rejRow: 0, fullW: 4000, timers: [], lastSpeak: 0, lastHint: '', grab: 'photo', badRow: 0, last: null };
  loadLandmarker().then((v) => { S.lm = v; });                                      // معالم الوجه: إرشاد حي دقيق وقص العينين (إن توفرت المكتبة)
  const secure = window.isSecureContext && !!navigator.mediaDevices?.getUserMedia;
  const required = cfg.required_shots, minValid = cfg.min_valid_shots;
  const eligible = () => S.shots.filter((x) => x.accepted && x.eligible).length;
  const front = () => S.facing === 'front';

  // ---- واجهة
  const video = h('video', { playsInline: true, muted: true, autoplay: true, style: 'object-fit:contain' });
  const guide = document.createElementNS(NS, 'svg'); guide.setAttribute('class', 'guide'); guide.setAttribute('viewBox', '0 0 100 100'); guide.setAttribute('preserveAspectRatio', 'none');
  guide.innerHTML = '<g fill="none" stroke="rgba(255,255,255,.75)" stroke-width=".5" stroke-dasharray="2 1.5"><rect x="9" y="30" width="36" height="38" rx="4"/><rect x="55" y="30" width="36" height="38" rx="4"/><line x1="50" y1="22" x2="50" y2="76"/></g>';
  const boxes = document.createElementNS(NS, 'g'); guide.append(boxes);
  const hints = h('div', { class: 'hint', 'aria-live': 'polite' });
  const stage = h('div', { class: 'stage', hidden: true }, video, guide, hints);
  const dist = h('span', { class: 'chip' }, icon('eye'), 'الدقة: —');
  const lockBadge = h('span', { class: 'chip' }, icon('lock'), 'التركيز: تلقائي');
  const startBtn = h('button', { class: 'btn primary lg', onclick: () => start() }, icon('camera'), 'فتح الكاميرا');
  const shutter = h('button', { class: 'shutter', 'aria-label': 'التقاط صورة', disabled: true, onclick: () => capture() });
  const torchBtn = h('button', { class: 'btn', onclick: () => setTorch(!S.torch), hidden: true }, icon('zap'), 'الفلاش');
  const flipBtn = h('button', { class: 'btn', onclick: () => flip(), hidden: true }, icon('refresh'), 'الكاميرا الأمامية');
  const autoBtn = h('button', { class: 'btn', onclick: () => { S.auto = !S.auto; paintToggles(); } }, icon('camera'), 'التقاط تلقائي');
  const voiceBtn = h('button', { class: 'btn', onclick: () => { S.voice = !S.voice; paintToggles(); if (S.voice) say('تم تفعيل الإرشاد الصوتي', true); } }, icon('volume'), 'إرشاد صوتي');
  const focusBtn = h('button', { class: 'btn', onclick: () => toggleFocus(), hidden: true }, icon('lock'), 'تثبيت التركيز');
  const modeBtn = h('button', { class: 'btn', onclick: () => { S.grab = S.grab === 'photo' ? 'frame' : 'photo'; paintToggles(); }, hidden: true }, icon('image'), '');
  const nativeIn = h('input', { type: 'file', accept: 'image/*', capture: 'environment', hidden: true, onchange: (e) => pick(e.target, 'camera_native') });
  const galleryIn = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true, onchange: (e) => pick(e.target, 'gallery') });
  const slots = h('div', { class: 'slots', role: 'list', 'aria-label': 'الصور المطلوبة' });
  const rejected = h('div', { class: 'grid', style: 'margin-top:.8rem' });
  const checklist = h('div', { class: 'checks', 'aria-label': 'معايير الصورة' }, CHECKS.map(([k, l]) => h('div', { class: 'ck', dataset: { k } }, h('span', { class: 'ckd' }), l)));
  const tips = h('div', { class: 'alert warn', hidden: true }, icon('info'), h('p', {}, 'تكررت الصور المرفوضة. قرّب الهاتف حتى تملأ العينان نصف عرض الإطار (الدقة ≥ 20)، ثبّت الهاتف بكلتا يديك، وانظر مباشرة إلى العدسة.'));
  const finish = h('button', { class: 'btn primary lg', disabled: true, onclick: () => onChange?.('finish') }, icon('check'), h('span', {}, 'إنهاء وتحليل'));
  const msg = h('div', { class: 'small muted', 'aria-live': 'polite', style: 'text-align:center;min-height:1.4em' });
  const detail = h('div', { class: 'tiny muted', style: 'text-align:center' });
  const cnt = h('span', { class: 'chip brand' });

  const fallback = h('div', { class: 'alert info', hidden: secure }, icon('info'), h('div', {},
    h('p', {}, h('b', {}, 'الكاميرا المباشرة غير متاحة في هذا الاتصال. '), 'افتح المنصة بالرابط الآمن (https). ويمكنك الآن استخدام تطبيق كاميرا الهاتف أو اختيار عدة صور دفعة واحدة، وتُفحص بالمعايير نفسها.')));
  const drop = h('div', { class: 'drop', tabindex: 0, role: 'button', 'aria-label': 'اختيار صور', onclick: () => galleryIn.click(), onkeydown: (e) => (e.key === 'Enter' || e.key === ' ') && galleryIn.click() },
    icon('upload'), h('div', {}, h('b', {}, 'اسحب الصور هنا أو اضغط لاختيار عدة صور دفعة واحدة'), h('div', { class: 'tiny muted' }, 'تُفحص كل صورة بالمعايير نفسها. تدخل القرار الصورة التي تثبت خصائصها أنها لقطة كاميرا غير معدَّلة؛ وغيرها تُحفظ في الأرشيف.')));
  ['dragenter', 'dragover'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add('over'); }));
  ['dragleave', 'drop'].forEach((ev) => drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.remove('over'); }));
  drop.addEventListener('drop', (e) => runQueue([...(e.dataTransfer?.files || [])], 'gallery'));
  const alt = h('div', { class: 'row', style: 'justify-content:center' }, h('button', { class: 'btn', onclick: () => nativeIn.click() }, icon('camera'), 'التقاط بتطبيق كاميرا الهاتف'), nativeIn, galleryIn);

  root.append(h('div', { class: 'grid' }, fallback, secure ? startBtn : null, stage,
    h('div', { class: 'row', style: 'justify-content:center' }, dist, lockBadge),
    checklist,
    h('div', { class: 'row', style: 'justify-content:center;gap:1rem' }, autoBtn, shutter, voiceBtn),
    h('div', { class: 'row', style: 'justify-content:center' }, flipBtn, torchBtn, focusBtn, modeBtn), msg, alt, drop,
    h('div', { class: 'card flat' }, h('div', { class: 'row between' }, h('h3', {}, 'الصور المقبولة'), cnt), slots, detail, rejected, tips),
    h('div', { class: 'row', style: 'justify-content:flex-end' }, finish)));

  const onStyle = 'background:var(--brand-soft);color:var(--brand);border-color:var(--brand)';
  function paintToggles() {
    autoBtn.style.cssText = S.auto ? onStyle : ''; voiceBtn.style.cssText = S.voice ? onStyle : ''; torchBtn.style.cssText = S.torch ? onStyle : ''; focusBtn.style.cssText = S.focusLocked ? onStyle : '';
    modeBtn.replaceChildren(icon('image'), S.grab === 'photo' ? 'الالتقاط: صورة كاملة الدقة' : 'الالتقاط: إطار الفيديو');
    flipBtn.replaceChildren(icon('refresh'), front() ? 'الكاميرا الخلفية' : 'الكاميرا الأمامية');
    video.style.transform = front() ? 'scaleX(-1)' : '';
  }
  paintToggles();
  const say = (t, force = false) => { if (!S.voice || !('speechSynthesis' in window) || !t || (!force && Date.now() - S.lastSpeak < 3500)) return; S.lastSpeak = Date.now(); const u = new SpeechSynthesisUtterance(t); u.lang = 'ar-SA'; speechSynthesis.cancel(); speechSynthesis.speak(u); };

  function paintSlots() {
    const ok = S.shots.filter((x) => x.accepted);
    const n = Math.max(required, ok.length);
    const cells = Array.from({ length: n }, (_, i) => {
      const x = ok[i];
      if (!x) return h('div', { class: 'slot', role: 'listitem' }, i - ok.length < S.pending ? h('span', { class: 'spin' }) : `صورة ${i + 1}`);
      return h('div', { class: 'slot ok', role: 'listitem' }, h('img', { src: fileUrl(sid, 'thumb', x.id), alt: `صورة ${i + 1}`, onclick: () => lightbox(fileUrl(sid, 'shot', x.id)) }),
        h('button', { class: 'x', 'aria-label': 'حذف الصورة', onclick: () => del(x) }, icon('x')),
        h('span', { class: 'tag' }, x.eligible ? `دقة ${x.tier} ✓` : x.source === 'gallery' ? 'أرشيف (خصائصها لا تكفي)' : `دقة ${x.tier || '—'} (أرشيف)`));
    });
    slots.replaceChildren(...cells);
    const bad = S.shots.filter((x) => !x.accepted).slice(-4);
    rejected.replaceChildren(...bad.map((x) => h('div', { class: 'row' }, h('span', { class: 'chip refer' }, icon('x'), 'مرفوضة'), ...x.reasons_ar.map((r) => h('span', { class: 'chip' }, r)))));
    cnt.textContent = `${eligible()} من ${required}`;
    finish.disabled = eligible() < minValid;
    finish.lastChild.textContent = eligible() >= required ? 'تمت الصور المطلوبة: إنهاء وتحليل' : eligible() >= minValid ? `إنهاء وتحليل (${eligible()} صور)` : `يلزم ${minValid} صور صالحة على الأقل`;
    tips.hidden = S.rejRow < 3;
    shutter.disabled = !S.stream || S.capturing || S.pending >= 3;
    const L = S.last;
    detail.textContent = L ? `آخر صورة: ${L.size ? L.size[0] + '×' + L.size[1] : ''} · الدقة ${L.px_per_mm ? L.px_per_mm.toFixed(1) : '—'} بكسل/ملم · الحدة ${L.sharpness ? L.sharpness.toFixed(0) : '—'}` : '';
  }
  async function del(x) { try { await api.deleteShot(sid, x.id); S.shots = S.shots.filter((y) => y !== x); paintSlots(); } catch (e) { toast(e.message, true); } }

  // ---- رفع وفحص (متوازٍ)
  // قص حزمة العينين بدقتها الأصلية بمعالم الوجه قبل الفحص (هذا ما يجعل المقسِّم يرى العينين كبيرتين وواضحتين). null = تخطّى المستخدم الصورة.
  async function prepare(blob) {
    // الصورة الأولى بعد فتح الصفحة قد تصل قبل انتهاء تحميل المعالم: ننتظر (حداً أقصى 25 ث) بدل إرسال الصورة كاملة فتُرفض «لم أجد العينين»
    if (!S.lm) S.lm = await Promise.race([loadLandmarker(), new Promise((r) => setTimeout(() => r(null), 25000))]);
    if (!S.lm) return { blob, crop: null };
    let bmp;
    try { bmp = await createImageBitmap(blob, { imageOrientation: 'from-image' }); } catch { return { blob, crop: null }; }
    try {
      let box = null;
      try { const lms = S.lm.image.detect(bmp).faceLandmarks?.[0]; if (lms) box = bandBox(metricsOf(lms, bmp.width, bmp.height), cfg.guide); } catch { /* نكمل بلا كشف */ }
      if (!box) return { blob, crop: null };                                          // وجه غير ظاهر كاملاً (لقطة قريبة جداً): نرسل الأصل كما هو
      return { blob: await cropBlob(bmp, box), crop: { how: 'auto', box: [box.x, box.y, box.w, box.h], src: [bmp.width, bmp.height], exif: await readExif(blob) } };
    } finally { bmp.close?.(); }
  }
  // ضبط يدوي لمنطقة العينين لصورة رفضها الفحص لأن العينين لم تُوجدا
  async function manual(blob) {
    let bmp;
    try { bmp = await createImageBitmap(blob, { imageOrientation: 'from-image' }); } catch { return null; }
    try {
      const box = await cropDialog(bmp, cfg.guide);
      return box ? { blob: await cropBlob(bmp, box), crop: { how: 'manual', box: [box.x, box.y, box.w, box.h], src: [bmp.width, bmp.height], exif: await readExif(blob) } } : null;
    } finally { bmp.close?.(); }
  }
  async function submit(blob, source, crop) {
    S.pending++; paintSlots();
    let result = null;
    try {
      const r = await api.shot(sid, blob, source, { focus: S.focusLocked, torch: S.torch, grab: S.grab, crop, ...pickSettings() }, S.facing);
      result = r;
      S.shots.push({ ...r.shot, accepted: r.accepted, eligible: r.eligible, reasons_ar: r.reasons_ar });
      S.last = r.shot; S.rejRow = r.accepted ? 0 : S.rejRow + 1;
      if (source === 'camera') {
        const weak = r.reasons.some((x) => ['no_glint', 'dark', 'no_eyes', 'burnt'].includes(x));
        S.badRow = r.accepted ? 0 : (weak ? S.badRow + 1 : 0);
        if (S.badRow >= 2 && S.grab === 'photo' && S.stream) { S.grab = 'frame'; S.badRow = 0; paintToggles(); toast('بدّلتُ الالتقاط إلى إطار الفيديو لتحسين النتيجة'); }
      }
      if (r.accepted) { navigator.vibrate?.(60); msg.textContent = r.eligible ? (r.shot.tier === 'B' && r.shot.px_per_mm ? `قُبلت ✓ (دقة B تكفي للجفن والاحمرار؛ للانحراف قرّب نحو ${Math.max(5, Math.round(((1 - r.shot.px_per_mm / 20) * 100) / 5) * 5)}%)` : 'قُبلت الصورة ✓') : 'قُبلت للأرشيف فقط (لا تدخل القرار).'; say(r.eligible ? `تمت الصورة ${eligible()}` : ''); }
      else { msg.textContent = 'رُفضت: ' + r.reasons_ar.join('، '); say(r.reasons_ar[0]); }
    } catch (e) { msg.textContent = e.message; toast(e.message, true); }
    S.pending--; S.streak = 0; paintSlots(); onChange?.('shots');
    return result;
  }
  async function runQueue(files, source) {                                          // عدة ملفات دفعة واحدة، 3 بالتوازي
    const list = files.filter((f) => f && f.type.startsWith('image/'));
    if (!list.length) return toast('اختر صوراً فقط', true);
    msg.textContent = `جارٍ فحص ${list.length} صور…`;
    let i = 0;
    await Promise.all(Array.from({ length: Math.min(3, list.length) }, async () => { while (i < list.length) {
      const f = list[i++], p = await prepare(f), r = await submit(p.blob, source, p.crop);
      if (r && !r.accepted && !p.crop && S.lm && r.reasons.some((x) => ['no_eyes', 'one_eye'].includes(x))) {          // لم نجد العينين: دعه يحدّدهما يدوياً مرة واحدة
        msg.textContent = 'لم أجد العينين تلقائياً في هذه الصورة. حدّدهما يدوياً.';
        const m = await manual(f); if (m) await submit(m.blob, source, m.crop);
      }
    } }));
    msg.textContent = `اكتمل فحص ${list.length} صور.`;
  }
  async function pick(input, source) { const fs = [...(input.files || [])]; input.value = ''; await runQueue(fs, source); }
  function pickSettings() { const s = S.track?.getSettings?.() || {}; return { w: s.width, h: s.height, fd: s.focusDistance, exp: s.exposureTime, iso: s.iso, ct: s.colorTemperature }; }

  async function frameGrab() {
    const c = document.createElement('canvas'); c.width = video.videoWidth; c.height = video.videoHeight; c.getContext('2d').drawImage(video, 0, 0);
    return await new Promise((res) => c.toBlob(res, 'image/jpeg', 0.95));
  }
  async function grabPhoto() {
    if (S.grab === 'photo' && S.ic) {
      try {
        const o = { fillLightMode: 'off' };                                         // الفلاش المستمر (torch) يضيء بالمسار نفسه
        if (S.photoCaps?.imageWidth?.max) { o.imageWidth = S.photoCaps.imageWidth.max; if (S.photoCaps.imageHeight?.max) o.imageHeight = S.photoCaps.imageHeight.max; }
        return await S.ic.takePhoto(o);
      } catch { /* نرجع للقطة من الفيديو */ }
    }
    return frameGrab();
  }
  async function capture() { if (S.capturing || !S.stream || S.pending >= 3) return; S.capturing = true; paintSlots(); const b = await grabPhoto(); const p = b ? await prepare(b) : null; S.capturing = false; if (p) submit(p.blob, 'camera', p.crop); paintSlots(); }

  // ---- التشغيل
  async function open() {
    const constraints = { video: { facingMode: { ideal: front() ? 'user' : 'environment' }, width: { ideal: 4032 }, height: { ideal: 3024 } }, audio: false };
    S.stream = await navigator.mediaDevices.getUserMedia(constraints);
    S.track = S.stream.getVideoTracks()[0]; video.srcObject = S.stream; await video.play().catch(() => {});
    stage.hidden = false; S.caps = S.track.getCapabilities?.() || {}; S.ic = null; S.photoCaps = null; S.focusLocked = false;
    if (window.ImageCapture) { try { S.ic = new ImageCapture(S.track); S.photoCaps = await S.ic.getPhotoCapabilities(); } catch { /* بلا قدرات صورة */ } }
    S.fullW = S.photoCaps?.imageWidth?.max || S.track.getSettings().width || video.videoWidth || 4000;
    torchBtn.hidden = front() || !S.caps.torch; S.torch = false;
    if (!front() && S.caps.torch) await setTorch(true);
    focusBtn.hidden = !(S.caps.focusMode?.includes('manual') && S.track.getSettings().focusDistance != null);
    focusBtn.replaceChildren(icon('lock'), 'تثبيت التركيز'); lockBadge.replaceChildren(icon('lock'), 'التركيز: تلقائي'); lockBadge.className = 'chip';
    modeBtn.hidden = !S.ic; flipBtn.hidden = false;
    paintToggles(); paintSlots();
  }
  async function start() {
    startBtn.disabled = true;
    try { await open(); } catch (e) {
      startBtn.disabled = false;
      msg.textContent = e.name === 'NotAllowedError' ? 'تم رفض إذن الكاميرا. اسمح به من إعدادات المتصفح ثم أعد المحاولة.' : e.name === 'NotFoundError' ? 'لا توجد كاميرا في هذا الجهاز.' : 'تعذّر تشغيل الكاميرا: ' + (e.message || e.name);
      return;
    }
    startBtn.hidden = true; S.lm ? liveLocal() : live();
    document.addEventListener('visibilitychange', onVis);
  }
  async function flip() {
    flipBtn.disabled = true; S.stream?.getTracks().forEach((t) => t.stop());
    S.facing = front() ? 'back' : 'front';
    if (front()) { S.voice = true; toast('الكاميرا الأمامية: الإرشاد الصوتي مفعّل لأن الشاشة أمامك'); }
    try { await open(); } catch (e) { S.facing = front() ? 'back' : 'front'; msg.textContent = 'تعذّر تبديل الكاميرا: ' + (e.message || e.name); try { await open(); } catch { /* */ } }
    flipBtn.disabled = false; paintToggles();
  }
  const onVis = () => { if (document.hidden) say(''); };
  async function setTorch(on) { try { await S.track.applyConstraints({ advanced: [{ torch: on }] }); S.torch = on; } catch { S.torch = false; toast('تعذّر تشغيل الفلاش في هذا المتصفح', true); } paintToggles(); }
  async function toggleFocus() {                                                      // التعريض والتوازن يبقيان تلقائيين: قفلهما أحرق الصورة في تجارب الهاتف
    try {
      if (!S.focusLocked) { const d = S.track.getSettings().focusDistance; await S.track.applyConstraints({ advanced: [{ focusMode: 'manual', focusDistance: d }] }); S.focusLocked = true; lockBadge.replaceChildren(icon('lock'), 'التركيز: مثبّت'); lockBadge.className = 'chip ok'; focusBtn.replaceChildren(icon('lock'), 'فك التثبيت'); }
      else { await S.track.applyConstraints({ advanced: [{ focusMode: 'continuous' }] }); S.focusLocked = false; lockBadge.replaceChildren(icon('lock'), 'التركيز: تلقائي'); lockBadge.className = 'chip'; focusBtn.replaceChildren(icon('lock'), 'تثبيت التركيز'); }
    } catch { toast('هذا المتصفح لا يدعم تثبيت التركيز', true); }
    paintToggles();
  }

  // ---- الفحص الحي المحلي بمعالم الوجه (سريع، بدقة الفيديو الأصلية، ويقدّر دقة الصورة الكاملة قبل التقاطها)
  async function liveLocal() {
    if (S.dead) return;
    const g = cfg.guide;
    try {
      if (!S.capturing && !document.hidden && video.videoWidth && S.stream && video.readyState >= 2) {
        const W = video.videoWidth, H = video.videoHeight, lms = S.lm.video.detectForVideo(video, performance.now()).faceLandmarks?.[0];
        if (!lms) paintLive({ ready: false, checks: { eyes: false }, hints_ar: ['لا أرى وجهاً: وجّه الكاميرا نحو الوجه وابتعد قليلاً ليظهر مع العينين'], local: true });
        else {
          const m = metricsOf(lms, W, H), box = bandBox(m, g), px = pixelStats(video, m, box, g, (S.scratch ||= document.createElement('canvas')));
          const L = liveChecks(m, g, S.fullW, front() ? { ...px, glint: null } : px);
          if (front()) { L.checks.glint = null; L.hints = L.hints.filter((x) => !x.includes('الفلاش')); L.ready = L.hints.length === 0; }
          paintLive({ ready: L.ready, checks: L.checks, hints_ar: L.hints, px_per_mm_est: Math.round(L.ppm * 10) / 10, boxes: [[m.R.c[0] / W, m.R.c[1] / H, m.R.r / W], [m.L.c[0] / W, m.L.c[1] / H, m.L.r / W]], local: true });
        }
      }
    } catch { /* نتجاوز الإطار */ }
    S.timers.push(setTimeout(liveLocal, g.detect_interval_ms));
  }

  // ---- الفحص الحي عبر الخادم (احتياطي إن لم تتوفر مكتبة الوجه)
  async function live() {
    if (S.dead) return;
    try {
      if (!S.capturing && !document.hidden && video.videoWidth && S.stream) {
        const w = cfg.live_frame_width, c = document.createElement('canvas'); c.width = w; c.height = Math.round((w * video.videoHeight) / video.videoWidth);
        c.getContext('2d').drawImage(video, 0, 0, c.width, c.height);
        const blob = await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.7));
        const r = await api.live(blob, S.fullW, S.facing);
        if (!S.dead) paintLive(r);
      }
    } catch { /* نتجاوز: القبول النهائي على الخادم */ }
    S.timers.push(setTimeout(live, 600));
  }
  function paintLive(r) {
    S.ready = !!r.ready;
    dist.replaceChildren(icon('eye'), r.px_per_mm_est ? `الدقة ≈ ${r.px_per_mm_est} بكسل/ملم (المطلوب ${cfg.min_px_per_mm_a})` : 'الدقة: —');
    dist.className = 'chip ' + (r.px_per_mm_est >= cfg.min_px_per_mm_a ? 'ok' : r.px_per_mm_est ? 'unsure' : '');
    for (const [k] of CHECKS) {
      const v = r.checks?.[k], el = checklist.querySelector(`[data-k="${k}"]`);
      if (el) { el.dataset.s = v === true ? 'ok' : v === false ? 'bad' : 'na'; if (k === 'glint') el.hidden = front(); }
    }
    hints.replaceChildren(...(r.ready ? [h('span', { class: 'chip good' }, icon('check'), 'ممتاز، ثبّت الهاتف')] : r.hints_ar.slice(0, 3).map((t) => h('span', { class: 'chip bad' }, t))));
    const first = r.hints_ar?.[0] || '';
    if (first && first !== S.lastHint) say(first); S.lastHint = first;
    boxes.replaceChildren();
    guide.firstElementChild.style.display = r.local && r.boxes ? 'none' : '';                // الإطار الثابت للإرشاد فقط حين لا يُرى وجه
    const vw = video.videoWidth, vh = video.videoHeight, cw = stage.clientWidth, ch = stage.clientHeight;
    if (r.boxes && vw) {
      const sc = Math.min(cw / vw, ch / vh), ox = (cw - vw * sc) / 2, oy = (ch - vh * sc) / 2;
      for (let [nx, ny, nr] of r.boxes) {
        if (front()) nx = 1 - nx;                                                    // المعاينة الأمامية معكوسة
        const el = document.createElementNS(NS, 'ellipse');
        el.setAttribute('cx', ((ox + nx * vw * sc) / cw) * 100); el.setAttribute('cy', ((oy + ny * vh * sc) / ch) * 100);
        el.setAttribute('rx', ((nr * vw * sc) / cw) * 100); el.setAttribute('ry', ((nr * vw * sc) / ch) * 100);
        el.setAttribute('fill', 'none'); el.setAttribute('stroke', r.ready ? '#3ddc84' : '#ffd166'); el.setAttribute('stroke-width', '.7'); boxes.append(el);
      }
    }
    S.streak = S.ready ? S.streak + 1 : 0;
    if (S.auto && S.ready && S.streak >= (r.local ? 6 : 2) && !S.capturing && eligible() + S.pending < required) { S.streak = 0; capture(); }
  }

  paintSlots();
  return {
    shots: () => S.shots,
    destroy() { S.dead = true; S.timers.forEach(clearTimeout); document.removeEventListener('visibilitychange', onVis); S.stream?.getTracks().forEach((t) => t.stop()); if ('speechSynthesis' in window) speechSynthesis.cancel(); },
  };
}
