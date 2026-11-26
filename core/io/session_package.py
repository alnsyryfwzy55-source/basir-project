"""قراءة حزمة الجلسة من تطبيق التصوير (المخطط 1.1، docs/session_package.md) والتحقق منها قبل أي معالجة.

الحزمة مدخل غير موثوق: مسارات آمنة، حجم محدود، امتدادات صور فقط، ولا يُؤخذ من البيان إلا الحقول المعروفة (بلا معرّفات هوية).
ما يدّعيه التطبيق عن الجودة (tier, quality) لا يُعتمد: المنصة تعيد فحص كل صورة بنفسها (ADR-34).
"""
from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass

SUPPORTED = ("1.1",)
MAX_TOTAL = 600 * 1024 ** 2
MAX_FILE = 40 * 1024 ** 2
MAX_SHOTS = 40
IMG_EXT = (".jpg", ".jpeg", ".png")


class PackageError(ValueError):
    pass


@dataclass
class PackagedShot:
    step: str
    name: str
    source: str            # camera | gallery (كما ادّعى التطبيق؛ gallery يبقى للأرشيف)
    data: bytes
    claimed_tier: str | None
    crop: tuple | None = None   # قص حزمة العينين كنسب (l,t,r,b) من الأصل بعد تدويره بـ EXIF؛ يحدده المستخدم في التطبيق


def _safe(name: str) -> bool:
    return bool(name) and name.startswith("shots/") and ".." not in name.split("/") and "\\" not in name and not name.startswith("/") and name.lower().endswith(IMG_EXT)


def _crop_of(c) -> tuple | None:
    """قص صالح فقط: أربعة أعداد في [0,1]، l<r وt<b، وبعدان لا يقلان عن 5% من الصورة؛ وإلا يُهمل (يُحلَّل الأصل كاملاً)."""
    if not (isinstance(c, list) and len(c) == 4 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in c)):
        return None
    l, t, r, b = (float(x) for x in c)
    if not (0.0 <= l < r <= 1.0 and 0.0 <= t < b <= 1.0 and r - l >= 0.05 and b - t >= 0.05):
        return None
    return (l, t, r, b)


def crop_image_bytes(data: bytes, crop: tuple) -> bytes | None:
    """يقصّ الأصل (بعد تدوير EXIF الذي يطبّقه OpenCV) على مستطيل المستخدم بلا تغيير في البكسلات، ويحفظه PNG بلا فقد (قاعدة 11). None إن تعذّرت القراءة."""
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return None
    H, W = img.shape[:2]
    l, t, r, b = crop
    x0, x1, y0, y1 = int(round(l * W)), int(round(r * W)), int(round(t * H)), int(round(b * H))
    if x1 - x0 < 8 or y1 - y0 < 8:
        return None
    ok, buf = cv2.imencode(".png", img[y0:y1, x0:x1])
    return buf.tobytes() if ok else None


def read_package(blob: bytes) -> dict:
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile as e:
        raise PackageError("not a zip file") from e
    infos = {i.filename: i for i in z.infolist()}
    if sum(i.file_size for i in infos.values()) > MAX_TOTAL:
        raise PackageError("package too large")
    if "session.json" not in infos or infos["session.json"].file_size > 2 * 1024 ** 2:
        raise PackageError("session.json missing")
    try:
        man = json.loads(z.read("session.json").decode("utf-8"))
    except (ValueError, UnicodeDecodeError) as e:
        raise PackageError("session.json is not valid JSON") from e
    if not isinstance(man, dict) or man.get("schema_version") not in SUPPORTED:
        raise PackageError(f"unsupported schema_version (supported: {', '.join(SUPPORTED)})")
    entries = man.get("shots")
    if not isinstance(entries, list) or not entries:
        raise PackageError("no shots in package")
    if len(entries) > MAX_SHOTS:
        raise PackageError("too many shots")
    shots: list[PackagedShot] = []
    for e in entries:
        if not isinstance(e, dict):
            raise PackageError("bad shot entry")
        f = e.get("file")
        if isinstance(f, str) and f and "/" not in f and "\\" not in f:
            f = "shots/" + f                                         # بيان تطبيق التصوير القديم: اسم الملف نسبي لمجلد shots/ (ADR-41)
        if not isinstance(f, str) or not _safe(f):
            raise PackageError(f"unsafe or invalid file path: {f!r}")
        info = infos.get(f)
        if info is None:
            raise PackageError(f"file listed but missing: {f}")
        if info.file_size > MAX_FILE:
            raise PackageError(f"file too large: {f}")
        src = e.get("source") if e.get("source") in ("camera", "gallery") else "gallery"    # غير المعروف يُعامل كالأضعف
        shots.append(PackagedShot(str(e.get("step") or "primary_gaze")[:40], f, src, z.read(f), e.get("tier") if e.get("tier") in ("A", "B") else None, _crop_of(e.get("crop"))))
    dev = man.get("device") if isinstance(man.get("device"), dict) else ({"model": man["device"]} if isinstance(man.get("device"), str) else {})
    return {"manifest": {"schema_version": man["schema_version"], "protocol": str(man.get("protocol") or "")[:40],
                         "quality_config": str(man.get("quality_config") or "")[:40], "device_model": str(dev.get("model") or "")[:80],
                         "finalized": bool(man.get("finalized")), "app_rejected": len(man.get("rejected") or [])}, "shots": shots}
