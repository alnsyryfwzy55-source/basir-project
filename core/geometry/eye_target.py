"""قياس الحوف (مطابقة بيضاوية دون البكسل) ومركز اللمعة، ثم متجه (اللمعة ← مركز الحوف) (المرحلة 0، ADR-07/08/16).

طريقة كلاسيكية بلا تدريب: من مركز تقريبي تُؤخذ مقاطع شعاعية، وتُحدَّد حافة القزحية بدقة دون البكسل
عند أقصى تدرّج (استيفاء قمي مكافئ)، ثم تُطابَق ضلعاً بيضاوياً مع رفض القيم الشاذة (حلقة تكرارية).
اللمعة: مركز ثقل البكسلات المشبعة تقريباً داخل نافذة قرب المركز، موزوناً بعد طرح الخلفية.
القياس على الإطار الأصلي (قاعدة 11): لا شحذ ولا تكبير.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from core.geometry.ellipse import fit_ellipse_ransac


@dataclass(frozen=True)
class Limbus:
    center: tuple[float, float]
    axes: tuple[float, float]      # نصف المحورين (a, b)
    angle_deg: float
    n_points: int
    n_inliers: int
    rms_px: float
    arc_coverage: float = 1.0


class MeasureError(RuntimeError):
    pass


def _bilinear(img: np.ndarray, xs: np.ndarray, ys: np.ndarray) -> np.ndarray:
    return cv2.remap(img, xs.astype(np.float32), ys.astype(np.float32), cv2.INTER_LINEAR,
                     borderMode=cv2.BORDER_REPLICATE)


def fit_limbus(gray: np.ndarray, approx_center: tuple[float, float], approx_radius: float,
               n_rays: int = 120, search: float = 0.35, dark_inside: bool = True,
               exclude_xy: tuple[float, float] | None = None, exclude_r: float = 0.0) -> Limbus:
    """يرجع بيضاوي الحوف. يرفع MeasureError إن لم يُوجد ما يكفي من نقاط الحافة (لا تخمين)."""
    if gray.ndim != 2:
        raise ValueError("expected a single-channel image")
    img = gray.astype(np.float32)
    cx0, cy0 = approx_center
    r_lo, r_hi = approx_radius * (1 - search), approx_radius * (1 + search)
    rs = np.arange(r_lo, r_hi, 0.25, dtype=np.float32)
    pts = []
    for t in np.linspace(0, 2 * np.pi, n_rays, endpoint=False):
        xs, ys = cx0 + rs * np.cos(t), cy0 + rs * np.sin(t)
        if exclude_xy is not None and np.hypot(xs.mean() - exclude_xy[0], ys.mean() - exclude_xy[1]) < exclude_r:
            continue
        prof = cv2.GaussianBlur(_bilinear(img, xs, ys).reshape(1, -1), (0, 0), 1.0).ravel()
        g = np.gradient(prof)
        k = int(np.argmax(g) if dark_inside else np.argmin(g))   # داخل داكن ← الحافة قفزة موجبة نحو الخارج
        if k <= 0 or k >= len(rs) - 1:
            continue
        if abs(g[k]) < 2.0:                                     # لا حافة حقيقية على هذا الشعاع
            continue
        y0, y1, y2 = g[k - 1], g[k], g[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.0 if den == 0 else 0.5 * (y0 - y2) / den
        r = rs[k] + float(np.clip(off, -0.5, 0.5)) * 0.25
        pts.append((cx0 + r * np.cos(t), cy0 + r * np.sin(t)))
    if len(pts) < 20:
        raise MeasureError(f"too few edge points ({len(pts)})")
    try:
        e = fit_ellipse_ransac(np.array(pts, np.float64), inlier_px=0.6, radius_hint=approx_radius)
    except ValueError as err:
        raise MeasureError(str(err)) from err
    return Limbus(e.center, e.axes, e.angle_deg, e.n_points, e.n_inliers, e.rms_px, e.arc_coverage)


def _edge_points(img, center, radius, n_rays, search, dark_inside=True):
    cx0, cy0 = center
    rs = np.arange(radius * (1 - search), radius * (1 + search), 0.25, dtype=np.float32)
    pts = []
    for t in np.linspace(0, 2 * np.pi, n_rays, endpoint=False):
        xs, ys = cx0 + rs * np.cos(t), cy0 + rs * np.sin(t)
        prof = cv2.GaussianBlur(_bilinear(img, xs, ys).reshape(1, -1), (0, 0), 1.0).ravel()
        g = np.gradient(prof)
        k = int(np.argmax(g) if dark_inside else np.argmin(g))
        if k <= 0 or k >= len(rs) - 1 or abs(g[k]) < 2.0:
            continue
        y0, y1, y2 = g[k - 1], g[k], g[k + 1]
        den = y0 - 2 * y1 + y2
        off = 0.0 if den == 0 else 0.5 * (y0 - y2) / den
        r = rs[k] + float(np.clip(off, -0.5, 0.5)) * 0.25
        pts.append((cx0 + r * np.cos(t), cy0 + r * np.sin(t)))
    return np.array(pts, np.float64)


LIMBUS_RADIUS_TOL = (0.88, 1.12)      # مبدئي: قطر الحوف يتفاوت بين الأفراد بنحو ±5%، نسمح بضعف ذلك لقبول القياس
LIMBUS_MAX_ASPECT = 1.25              # ميل أكبر من نحو 37 درجة لا يُتوقع في النظرة الأمامية القريبة
MIN_INLIER_FRACTION = 0.5
LIMBUS_MIN_ARC = 0.8                  # محافظ: عند غطاء قوسي 0.6 إلى 0.7 بلغ خطأ المركز الاصطناعي 5 بكسل بلا رفض؛ عند ≥ 0.8 أقل من 0.4


def fit_limbus_constrained(gray: np.ndarray, approx_center: tuple[float, float], expected_radius_px: float,
                           n_rays: int = 120, min_arc: float = LIMBUS_MIN_ARC) -> Limbus:
    """مطابقة الحوف مع قيد فيزيائي على الحجم (نصف قطر الحوف المتوقع بالبكسل من المعايرة، ± LIMBUS_RADIUS_TOL).

    القيد يمنع التقاط حافة الجفن بدل الحوف (حافتا الاثنين متشابهتا القطبية). البدء من عدة مراكز لأن مركز الكتلة
    الداكنة ينحاز حين يقص الجفن القزحية. القياس يُرفض (MeasureError) إن لم يتحقق الحجم أو الشكل أو نسبة المقبولين أو الغطاء القوسي.
    ملاحظة: القيد يخص الرفض فقط؛ مقياس بكسل/ملم يأتي من ملصق المعايرة (ADR-09) لا من هذا الافتراض.
    """
    img = gray.astype(np.float32)
    R = float(expected_radius_px)
    cands = [(approx_center[0] + dx * R, approx_center[1] + dy * R)
             for dy in (0.0, -0.3, 0.3, -0.5, 0.5) for dx in (0.0, -0.25, 0.25)]
    best, best_score = None, -1.0
    for c in cands:
        pts = _edge_points(img, c, R, n_rays, 0.4)
        if len(pts) < 20:
            continue
        try:
            e = fit_ellipse_ransac(pts, inlier_px=0.8, radius_hint=R, min_arc=min_arc, max_aspect=LIMBUS_MAX_ASPECT,
                                   radius_tol=LIMBUS_RADIUS_TOL)
        except ValueError:
            continue
        if e.n_inliers / e.n_points < MIN_INLIER_FRACTION:
            continue
        score = e.n_inliers * e.arc_coverage
        if score > best_score:
            best, best_score = e, score
    if best is None:
        raise MeasureError("no limbus ellipse satisfies the size/shape/arc constraints")
    c = best.center
    for _ in range(2):                                              # تنقيح من المركز المطابَق بنافذة ضيقة
        pts = _edge_points(img, c, (best.axes[0] + best.axes[1]) / 2, n_rays, 0.1)
        try:
            e = fit_ellipse_ransac(pts, inlier_px=0.6, radius_hint=R, min_arc=min_arc, max_aspect=LIMBUS_MAX_ASPECT,
                                   radius_tol=LIMBUS_RADIUS_TOL)
        except ValueError:
            break
        if e.n_inliers / e.n_points < MIN_INLIER_FRACTION:
            break
        best, c = e, e.center
    return Limbus(best.center, best.axes, best.angle_deg, best.n_points, best.n_inliers, best.rms_px, best.arc_coverage)


def fit_pupil(gray: np.ndarray, approx_center: tuple[float, float], approx_radius: float, **kw) -> Limbus:
    """حدّ الحدقة بالطريقة نفسها (الداخل أغمق من القزحية). المعامل approx_radius تقدير نصف قطر الحدقة."""
    return fit_limbus(gray, approx_center, approx_radius, **kw)


def find_glint(gray: np.ndarray, around: tuple[float, float], radius: float, min_peak: float = 200.0, min_contrast: float = 60.0) -> tuple[float, float]:
    """مركز اللمعة (x, y) بمتوسط موزون للبكسلات فوق نصف الارتفاع، داخل دائرة حول around. يرفع MeasureError إن غابت."""
    h, w = gray.shape
    x0, x1 = int(max(around[0] - radius, 0)), int(min(around[0] + radius + 1, w))
    y0, y1 = int(max(around[1] - radius, 0)), int(min(around[1] + radius + 1, h))
    win = gray[y0:y1, x0:x1].astype(np.float32)
    if win.size:   # دائرة لا مربع: ركن المربع قد يخرج من القزحية إلى خلفية فاتحة فيُلتقط خطأً كلمعة
        yy0, xx0 = np.indices(win.shape)
        outside = np.hypot(xx0 + x0 - around[0], yy0 + y0 - around[1]) > radius
        win = np.where(outside, 0.0, win).astype(np.float32)
    if win.size == 0:
        raise MeasureError("no glint found")
    pk = np.unravel_index(int(np.argmax(win)), win.shape)
    base = float(np.median(win[win > 0])) if (win > 0).any() else 0.0
    # العتبتان مبدئيتان (تُعايَران على فيديو الهاتف الحقيقي): قمة عالية وتباين كافٍ عن الخلفية المحيطة.
    # التعريض القصير والضغط يخفضان قمة اللمعة عن 255، فلا نشترط التشبع الكامل.
    if win[pk] < min_peak or win[pk] - base < min_contrast:
        raise MeasureError("no glint found")
    half = base + 0.5 * (float(win[pk]) - base)
    mask = (win >= half).astype(np.uint8)
    _, lab = cv2.connectedComponents(mask)
    mask = lab == lab[pk]
    wgt = (win - half) * mask
    wgt[wgt < 0] = 0
    s = wgt.sum()
    if s <= 0:
        raise MeasureError("degenerate glint")
    yy, xx = np.indices(win.shape)
    return float((wgt * xx).sum() / s + x0), float((wgt * yy).sum() / s + y0)


def glint_to_limbus_vector(gray: np.ndarray, approx_center, approx_radius, glint_radius: float | None = None,
                           expected_limbus_radius_px: float | None = None):
    """(dx, dy) بالبكسل: مركز اللمعة ناقص مركز الحوف. مع expected_limbus_radius_px يُستعمل الحوف المقيَّد (موصى به)."""
    glint_radius = glint_radius or approx_radius * 0.8
    g = find_glint(gray, approx_center, glint_radius)
    lim = (fit_limbus_constrained(gray, approx_center, expected_limbus_radius_px)
           if expected_limbus_radius_px else fit_limbus(gray, approx_center, approx_radius))
    return (g[0] - lim.center[0], g[1] - lim.center[1]), lim, g


def locate_iris(gray: np.ndarray) -> tuple[tuple[float, float], float]:
    """تقدير أولي لمركز القزحية ونصف قطرها من أكبر كتلة داكنة (هدف داكن على خلفية فاتحة)."""
    blur = cv2.GaussianBlur(gray, (0, 0), 2)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
    n, _, st, ce = cv2.connectedComponentsWithStats(bw)
    if n < 2:
        raise MeasureError("no iris-like dark blob")
    k = 1 + int(np.argmax(st[1:, 4]))
    return (float(ce[k][0]), float(ce[k][1])), float(np.sqrt(st[k, 4] / np.pi))
