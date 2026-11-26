"""نموذج عين ثلاثي الأبعاد مبسّط بحقيقة مرجعية لزاوية الدوران (المرحلة 1: «صور اصطناعية بدوران معروف»).

هندسة (ملم): مركز كرة العين E على بُعد D من الكاميرا (ثقب إبرة). مركز انحناء القرنية C = E + 5.6 a، حيث a محور بصري
يتجه نحو الكاميرا عند النظر الأمامي. القرنية كرة نصف قطرها R=7.8، والحوف دائرة نصف قطرها 5.9 في مستوى يبعد
sqrt(R²-5.9²) أمام C. اللمعة: مصدر ضوء عند الكاميرا ⇒ نقطة الانعكاس P = C + R u حيث u الوحدة من C نحو الكاميرا (دقيق).
لا انكسار قرني (الحدقة تُرسم بنصف قطرها الحقيقي) ولا جفن ولا هدب: الاصطناعي أسهل بكثير من العين الحقيقية.
القيم التشريحية متوسطات من الأدبيات العامة وليست قياساً لشخص، وتُستعمل لاختبار الخط الأنبوبي لا لمعايرة سريرية
(قاعدة المرحلة 3: المعامل السريري يُعايَر على النموذج الميكانيكي الحقيقي).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

R_CORNEA = 7.8
R_LIMBUS = 5.9
E_TO_C = 5.6
PUPIL_R = 2.0


@dataclass(frozen=True)
class Lids:
    """جفنان ثابتان بالنسبة للرأس (لا يدوران مع العين). النسب من قطر القزحية عند النظر الأمامي."""
    cover_upper: float = 0.0        # نسبة تغطية الجفن العلوي لأعلى القزحية (0.15 إلى 0.25 شائع في عين طبيعية)
    cover_lower: float = 0.0
    curvature: float = 0.35         # انحناء حافة الجفن (بلا وحدة)
    lashes: int = 0                 # عدد الرموش الداكنة المرسومة على حافة الجفن العلوي
    lash_len_px: float = 14.0
    skin: float = 170.0


@dataclass(frozen=True)
class EyeModel:
    distance_mm: float = 400.0
    px_per_mm: float = 20.0            # عند المسافة المرجعية
    center_px: tuple[float, float] = (320.0, 240.0)
    iris: float = 70.0
    pupil: float = 25.0
    sclera: float = 205.0
    glint_sigma: float = 2.0
    pupil_r_mm: float = PUPIL_R       # نصف قطر الحدقة الحقيقي (ملم)؛ الظاهر = × pupil_magnification
    eye_x_mm: float = 0.0              # موضع مركز العين أفقياً بالنسبة لمحور الكاميرا (العينان نحو ±31 ملم)؛ يغيّر زاوية رؤية الكاميرا للعين
    pupil_magnification: float = 1.0   # الانكسار القرني يكبّر الحدقة الظاهرة نحو 1.13 (تقريب؛ لا إزاحة)

    @property
    def f(self) -> float:
        return self.px_per_mm * self.distance_mm


def axis(yaw_deg: float, pitch_deg: float) -> np.ndarray:
    """المحور البصري (وحدة) نحو الكاميرا حين yaw=pitch=0 هو (0,0,-1). yaw أفقي (x+)، pitch رأسي (y+ للأسفل في الصورة)."""
    y, p = np.deg2rad(yaw_deg), np.deg2rad(pitch_deg)
    return np.array([np.sin(y) * np.cos(p), np.sin(p), -np.cos(y) * np.cos(p)])


def _proj(m: EyeModel, X: np.ndarray) -> np.ndarray:
    return np.stack([m.center_px[0] + m.f * X[..., 0] / X[..., 2], m.center_px[1] + m.f * X[..., 1] / X[..., 2]], -1)


def geometry(m: EyeModel, yaw_deg: float, pitch_deg: float):
    """يرجع (مركز الحوف px، موضع اللمعة px، نقاط الحوف px، نقاط الحدقة px) بالحقيقة المرجعية."""
    a = axis(yaw_deg, pitch_deg)
    E = np.array([m.eye_x_mm, 0.0, m.distance_mm])
    C = E + E_TO_C * a
    d_l = np.sqrt(R_CORNEA ** 2 - R_LIMBUS ** 2)
    L = C + d_l * a
    u = -C / np.linalg.norm(C)
    P = C + R_CORNEA * u
    e1 = np.cross(a, [0.0, 1.0, 0.0]); e1 /= np.linalg.norm(e1)
    e2 = np.cross(a, e1)
    t = np.linspace(0, 2 * np.pi, 720, endpoint=False)
    ring = lambda c, r: c + r * (np.cos(t)[:, None] * e1 + np.sin(t)[:, None] * e2)
    return _proj(m, L), _proj(m, P), _proj(m, ring(L, R_LIMBUS)), _proj(m, ring(L - 0.3 * a, m.pupil_r_mm))


def render(m: EyeModel, yaw_deg: float, pitch_deg: float, shape=(480, 640), ss: int = 8, lids: Lids | None = None,
           noise_sigma: float = 0.0, blur_sigma: float = 0.0, rng: np.random.Generator | None = None):
    """يرجع (صورة 8 بت، حقيقة مرجعية: مركز الحوف، اللمعة)."""
    h, w = shape
    L, P, lim, pup = geometry(m, yaw_deg, pitch_deg)
    big = np.full((h * ss, w * ss), m.sclera, np.float32)
    fp = lambda poly, col: cv2.fillPoly(big, [np.round((poly + 0.5) * ss - 0.5).astype(np.int32)], col)
    fp(lim, m.iris)
    if m.pupil_magnification != 1.0:
        pc = pup.mean(axis=0)
        pup = pc + (pup - pc) * m.pupil_magnification
    fp(pup, m.pupil)
    if lids is not None and (lids.cover_upper > 0 or lids.cover_lower > 0):
        _draw_lids(big, m, lids, ss, h, w, rng or np.random.default_rng(0))
    img = cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA)
    if blur_sigma > 0:
        img = cv2.GaussianBlur(img, (0, 0), blur_sigma)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    g = np.exp(-((xx - P[0]) ** 2 + (yy - P[1]) ** 2) / (2 * m.glint_sigma ** 2))
    img = img + (255.0 - img) * g
    if noise_sigma > 0:
        rng = rng or np.random.default_rng(0)
        img = img + rng.normal(0, noise_sigma, img.shape).astype(np.float32)
    return np.clip(img, 0, 255).astype(np.uint8), (tuple(L), tuple(P))


def _draw_lids(big, m: EyeModel, lids: Lids, ss: int, h: int, w: int, rng, skin=None, lash: float = 25.0) -> None:
    skin = lids.skin if skin is None else skin
    r_px = R_LIMBUS * m.px_per_mm * (m.distance_mm / (m.distance_mm - 0.0))
    cx0, cy0 = m.center_px
    xs = np.arange(0, w, 0.25)
    curve = lids.curvature * (xs - cx0) ** 2 / (2.0 * r_px)
    up = cy0 - r_px + lids.cover_upper * 2 * r_px + curve        # حافة علوية: تنزل عند الأطراف
    lo = cy0 + r_px - lids.cover_lower * 2 * r_px - curve
    pts = lambda ys, top: np.round(np.stack([(xs + 0.5) * ss - 0.5, (ys + 0.5) * ss - 0.5], 1)).astype(np.int32)
    if lids.cover_upper > 0:
        poly = np.concatenate([pts(up, True), [[w * ss, -1], [0, -1]]]).astype(np.int32)
        cv2.fillPoly(big, [poly], skin)
        for _ in range(lids.lashes):
            xi = rng.uniform(cx0 - r_px * 0.9, cx0 + r_px * 0.9)
            yi = cy0 - r_px + lids.cover_upper * 2 * r_px + lids.curvature * (xi - cx0) ** 2 / (2.0 * r_px)
            ang = rng.uniform(-0.5, 0.5)                                    # رموش تتدلى فوق القزحية
            p0 = ((xi + 0.5) * ss, (yi + 0.5) * ss)
            p1 = ((xi + 0.5 + np.sin(ang) * lids.lash_len_px) * ss, (yi + 0.5 + np.cos(ang) * lids.lash_len_px * 0.5) * ss)
            cv2.line(big, tuple(int(v) for v in p0), tuple(int(v) for v in p1), lash, int(1.5 * ss))
    if lids.cover_lower > 0:
        poly = np.concatenate([pts(lo, False), [[w * ss, h * ss + 1], [0, h * ss + 1]]]).astype(np.int32)
        cv2.fillPoly(big, [poly], skin)


def render_labels(m: EyeModel, yaw_deg: float, pitch_deg: float, shape=(480, 640), ss: int = 4, lids: Lids | None = None,
                  rng: np.random.Generator | None = None) -> np.ndarray:
    """خريطة فئات حقيقية للصورة نفسها (0 خلفية، 1 صلبة، 2 قزحية+حدقة، 3 جفن). مرجع لاختبار الأجزاء التي بعد التقسيم."""
    h, w = shape
    _, _, lim, _ = geometry(m, yaw_deg, pitch_deg)
    big = np.full((h * ss, w * ss), 1, np.uint8)
    cv2.fillPoly(big, [np.round((lim + 0.5) * ss - 0.5).astype(np.int32)], 2)
    if lids is not None and (lids.cover_upper > 0 or lids.cover_lower > 0):
        _draw_lids(big, m, lids, ss, h, w, rng or np.random.default_rng(0), skin=3, lash=3)
    return big[ss // 2::ss, ss // 2::ss].copy()
