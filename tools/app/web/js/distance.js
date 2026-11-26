// حساس المسافة: الكاميرا الأمامية + معالم الوجه، بلا أي معاينة على الشاشة (فلا شيء يغطي الأزرار). التقدير بنواة بايثون (core/calibration/webcam_distance)
// بقطر القزحية 11.7 ملم وزاوية الكاميرا من الجهاز؛ لا معايرة من المستخدم. لا يُخزَّن ولا يُرسل أي إطار.
import { loadLandmarker } from './landmarks.js';
import { frontHfov } from './device.js';

const med = (a) => { const s = [...a].sort((x, y) => x - y); return s[Math.floor(s.length / 2)]; };
function irisPx(f, W, H) {
  const d = (a, b) => Math.hypot((f[a].x - f[b].x) * W, (f[a].y - f[b].y) * H);
  const l = d(469, 471), r = d(474, 476);
  if (!(l > 0 && r > 0) || Math.abs(l - r) / Math.max(l, r) > 0.3) return null;
  return (l + r) / 2;
}

/** يبدأ القياس. onUpdate({cm, relUnc, tracking}) كل ~100 مللي ثانية. يرجع {stop()}. يرمي إن تعذّرت الكاميرا أو المكتبة. */
export async function startDistance(first) {
  let onUpdate = first;
  const lm = await loadLandmarker();
  if (!lm) throw new Error('مكتبة الوجه غير متوفرة');
  const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: 'user', width: { ideal: 1280 }, height: { ideal: 960 } }, audio: false });
  const video = document.createElement('video');
  video.playsInline = true; video.muted = true; video.srcObject = stream;
  video.style.cssText = 'position:fixed;width:2px;height:2px;opacity:0;pointer-events:none;inset-inline-start:0;bottom:0';
  document.body.append(video);
  await video.play();
  const hf = frontHfov(), buf = [];
  let dead = false, busy = false;
  const timer = setInterval(async () => {
    if (dead || busy || video.readyState < 2) return;
    busy = true;
    try {
      const W = video.videoWidth, H = video.videoHeight;
      const face = lm.video.detectForVideo(video, performance.now()).faceLandmarks?.[0];
      const p = face ? irisPx(face, W, H) : null;
      if (p) { buf.push(p); if (buf.length > 9) buf.shift(); } else if (buf.length) buf.shift();
      if (buf.length >= 5) {
        const r = await (await fetch('/api/distance', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ iris_px: buf, image_w: W, hfov_deg: hf.deg }) })).json();
        onUpdate(r.ok ? { cm: r.distance_mm / 10, relUnc: r.rel_unc, tracking: true, hfovSource: hf.source } : { cm: null, tracking: false });
      } else onUpdate({ cm: null, tracking: false });
    } catch { onUpdate({ cm: null, tracking: false }); }
    busy = false;
  }, 100);
  return { setHandler(fn) { onUpdate = fn; }, stop() { dead = true; clearInterval(timer); stream.getTracks().forEach((t) => t.stop()); video.remove(); }, median: () => (buf.length ? med(buf) : null) };
}
