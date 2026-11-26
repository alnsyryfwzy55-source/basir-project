// قراءة حقول EXIF من JPEG الأصلي قبل القص (القص يعيد الترميز ويفقدها). نسخة JavaScript من core/quality/provenance.py.
export async function readExif(blob) {
  try {
    const buf = new DataView(await blob.slice(0, 131072).arrayBuffer());
    if (buf.getUint16(0) !== 0xffd8) return null;
    let i = 2;
    while (i + 4 <= buf.byteLength) {
      if (buf.getUint8(i) !== 0xff) break;
      const m = buf.getUint8(i + 1), len = buf.getUint16(i + 2);
      if (m === 0xd9 || m === 0xda) break;
      if (m === 0xe1 && buf.getUint32(i + 4) === 0x45786966) return parseTiff(buf, i + 10);
      i += 2 + len;
    }
  } catch { /* بلا EXIF */ }
  return null;
}
function parseTiff(buf, base) {
  const le = buf.getUint16(base) === 0x4949, u16 = (o) => buf.getUint16(base + o, le), u32 = (o) => buf.getUint32(base + o, le), out = {};
  const str = (o, n) => { let s = ''; for (let k = 0; k < n; k++) { const c = buf.getUint8(base + o + k); if (!c) break; s += String.fromCharCode(c); } return s.trim(); };
  const ifd = (off, depth) => {
    if (depth > 2 || base + off + 2 > buf.byteLength) return;
    const n = Math.min(u16(off), 200);
    for (let k = 0; k < n; k++) {
      const o = off + 2 + 12 * k; if (base + o + 12 > buf.byteLength) return;
      const tag = u16(o), typ = u16(o + 2), cnt = u32(o + 4), size = ({ 1: 1, 2: 1, 3: 2, 4: 4, 5: 8 }[typ] || 1) * cnt, vo = size <= 4 ? o + 8 : u32(o + 8);
      if (base + vo + size > buf.byteLength) continue;
      let v = null;
      if (typ === 2) v = str(vo, cnt); else if (typ === 3) v = u16(vo); else if (typ === 4) v = u32(vo); else if (typ === 5) { const d = u32(vo + 4); v = d ? u32(vo) / d : null; }
      out[tag] = v;
      if (tag === 0x8769 && typeof v === 'number') ifd(v, depth + 1);
    }
  };
  ifd(u32(4), 0);
  return { make: out[0x010f], model: out[0x0110], software: out[0x0131], exposure_time: out[0x829a], iso: out[0x8827], datetime_original: out[0x9003], flash: out[0x9209], px_x: out[0xa002], px_y: out[0xa003] };
}
