// معرفة الجهاز من التطبيق الأصلي (BasiraBridge.deviceInfo): حجم الشاشة الحقيقي وزاوية الكاميرا الأمامية، فلا يُسأل المستخدم عنهما أبداً (ADR-47).
// خارج التطبيق (متصفح) لا معلومات موثوقة: ترجع null وتعرض الفحوص رسالة «يعمل داخل تطبيق بصير».
let cache;
export function device() {
  if (cache !== undefined) return cache;
  try { const raw = window.BasiraBridge?.deviceInfo?.(); cache = raw ? JSON.parse(raw) : null; } catch { cache = null; }
  return cache;
}
export const inApp = () => !!window.BasiraBridge;
/** بكسل فعلي لكل ملم (من xdpi) وبكسل CSS لكل ملم؛ null إن لم يتوفر. */
export function screenScale() {
  const d = device();
  if (!d || !(d.xdpi > 50)) return null;
  const dpr = window.devicePixelRatio || 1;
  return { physPerMm: d.xdpi / 25.4, cssPerMm: d.xdpi / 25.4 / dpr, dpr, source: 'xdpi' };
}
/** زاوية الكاميرا الأمامية الأفقية (درجة) ومصدرها: camera2 | model_default | default. */
export function frontHfov() {
  const d = device();
  return { deg: d?.frontHfovDeg || 70, source: d?.frontHfovSource || 'default' };
}
