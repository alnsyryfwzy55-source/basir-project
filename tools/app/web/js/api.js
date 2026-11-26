// عميل الواجهات: كل الطلبات تمر من هنا لمعالجة 401 وأخطاء الشبكة بشكل موحّد.
let onAuth = () => {};
export const setAuthHandler = (f) => { onAuth = f; };
async function req(method, path, body, raw = false, headers = {}) {
  let r;
  try {
    r = await fetch('/api/p' + path, { method, credentials: 'same-origin', headers: raw ? headers : { 'Content-Type': 'application/json', ...headers }, body: body == null ? undefined : raw ? body : JSON.stringify(body) });
  } catch { throw new Error('تعذّر الاتصال بالخادم. تحقق من الشبكة.'); }
  let data = null;
  try { data = await r.json(); } catch { /* غير JSON */ }
  if (r.status === 401) { onAuth(); throw new Error(data?.error === 'auth_required' ? 'سجّل الدخول أولاً' : (data?.error || 'غير مصرّح')); }
  if (!r.ok) throw new Error(data?.message || data?.error || 'تعذّر تنفيذ الطلب');
  return data;
}
export const api = {
  state: () => req('GET', '/state'), login: (pin) => req('POST', '/login', { pin }), config: () => req('GET', '/config'), stats: () => req('GET', '/stats'),
  patients: () => req('GET', '/patients'), createPatient: (d) => req('POST', '/patients', d),
  sessions: (q = '') => req('GET', '/sessions' + q), createSession: (d) => req('POST', '/sessions', d), session: (id) => req('GET', '/sessions/' + id),
  shot: (sid, blob, source, meta, camera = 'back') => req('POST', `/sessions/${sid}/shot?step=primary_gaze&source=${source}&camera=${camera}&meta=${encodeURIComponent(JSON.stringify(meta || {}).slice(0, 1400))}`, blob, true, { 'Content-Type': 'application/octet-stream' }),
  deleteShot: (sid, id) => req('POST', `/sessions/${sid}/shots/${id}/delete`, {}), finalize: (sid) => req('POST', `/sessions/${sid}/finalize`, {}),
  review: (sid, d) => req('POST', `/sessions/${sid}/review`, d), audit: (sid) => req('GET', `/sessions/${sid}/audit`), deleteSession: (sid) => req('POST', `/sessions/${sid}/delete`, {}),
  live: (blob, fullWidth, camera = 'back') => req('POST', `/live?full_width=${Math.round(fullWidth)}&camera=${camera}`, blob, true, { 'Content-Type': 'application/octet-stream' }),
  colorStart: (patient_id) => req('POST', '/color/start', { patient_id }), colorAnswer: (tid, i, answer) => req('POST', `/color/${tid}/answer`, { i, answer }), colorFinish: (tid) => req('POST', `/color/${tid}/finish`, {}),
  amslerEvaluate: (d) => req('POST', '/amsler/evaluate', d),
  screenSize: async (q) => (await fetch('/api/p/screen-size?' + q, { credentials: 'same-origin' })).json(),
  health: () => req('GET', '/health'),
  importPkg: (pid, blob) => req('POST', `/import?patient_id=${encodeURIComponent(pid)}`, blob, true, { 'Content-Type': 'application/zip' }),
};
export const fileUrl = (sid, kind, id) => `/api/p/sessions/${sid}/file/${kind}/${id}`;
