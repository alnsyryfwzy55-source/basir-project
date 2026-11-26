"""فحص التغطية والكشف من سلسلة زمنية للعينين (FR-14): كشف أحداث الغطاء، وحركة إعادة التثبيت بالاتجاه والسعة بدرجات المنشور.

مدخلات: لكل إطار ظهور كل عين (مقيسة أو لا) ودوران كل عين (x وy بدرجات المنشور من متجه اللمعة بمعايرة هيرشبرغ) أو NaN. الغطاء المعتم يُخفي العين
المغطاة (تفشل القياسات)، والرمش أقصر من `min_cover_s` فلا يُعدّ غطاءً.
علامتان: (1) **حول ظاهر**: عند تغطية العين أ تتحرك العين الأخرى ب لتأخذ التثبيت (ب كانت منحرفة)؛ حركة ب نحو الأنف = كانت خارجية (exo)،
نحو الصدغ = داخلية (eso). (2) **حول كامن**: عند كشف العين أ تعود من انحرافها إلى التثبيت؛ حركة أ نحو الأنف بعد الكشف = كانت خارجية (exophoria).
الاتجاه الأفقي بالأنف/الصدغ لا بيمين/يسار الصورة (OD أنفها +x، وOS أنفها −x). الرأسي: موجب = لأعلى (−y الصورة).
"""
from __future__ import annotations

from dataclasses import dataclass

from pathlib import Path

import numpy as np
import yaml

EYES = ("OD", "OS")


def load_detect_cfg(path: Path | None = None) -> dict:
    return yaml.safe_load((path or Path(__file__).resolve().parents[2] / "configs" / "pipeline_v1.yaml").read_text(encoding="utf-8"))["cover_detect"]


@dataclass(frozen=True)
class CoverEvent:
    eye: str
    frame_on: int
    frame_off: int            # أول إطار ظاهر بعد الكشف
    t_on_s: float
    t_off_s: float
    uncertain: bool = False   # حافة الحدث تقع عند رمش (العينان غائبتان): التوقيت غير مؤكد بنحو مدة الرمش


def _blink_mask(both: np.ndarray, max_len: int) -> np.ndarray:
    """فترات غياب العينين معاً الأقصر من max_len إطاراً = رمش؛ الأطول = فقدان وجه (لا تُستثنى)."""
    out = np.zeros_like(both)
    i, n = 0, len(both)
    while i < n:
        if not both[i]:
            i += 1; continue
        j = i
        while j < n and both[j]:
            j += 1
        if j - i <= max_len:
            out[i:j] = True
        i = j
    return out


def detect_cover_events(visible_od, visible_os, fps: float, min_cover_s: float = 0.8, max_gap_s: float = 0.2, max_blink_s: float = 0.4) -> list[CoverEvent]:
    """عين غير ظاهرة لمدة ≥ min_cover_s وبينما الأخرى ظاهرة = غطاء. فجوات أقصر من max_gap_s داخل الغطاء تُدمج. غياب العينين معاً = فقدان وجه لا غطاء."""
    if fps <= 0:
        raise ValueError("fps must be positive")
    vis = {"OD": np.asarray(visible_od, bool), "OS": np.asarray(visible_os, bool)}
    if vis["OD"].shape != vis["OS"].shape:
        raise ValueError("visibility series must have the same length")
    gap = int(round(max_gap_s * fps)); need = int(round(min_cover_s * fps))
    events = []
    both = _blink_mask(~vis["OD"] & ~vis["OS"], int(round(max_blink_s * fps)))      # رمش قصير بالعينين معاً (لا غطاء ولا فقدان وجه)
    for eye, other in (("OD", "OS"), ("OS", "OD")):
        hidden = ~vis[eye] & ~both
        i0 = 0
        while i0 < len(both):                                       # رمش داخل غطاء مستمر: العين المغطاة تبقى مغطاة؛ عند حافة الغطاء يُترك غير مؤكد
            if not both[i0]:
                i0 += 1; continue
            j0 = i0
            while j0 < len(both) and both[j0]:
                j0 += 1
            if i0 > 0 and j0 < len(both) and hidden[i0 - 1] and hidden[j0]:
                hidden[i0:j0] = True
            i0 = j0
        i, n = 0, len(hidden)
        while i < n:
            if not hidden[i]:
                i += 1; continue
            j = i
            while j < n:                                       # امتد عبر الفجوات القصيرة الظاهرة
                if hidden[j]:
                    j += 1; continue
                k = j
                while k < n and not hidden[k]:
                    k += 1
                if k - j <= gap and k < n:
                    j = k
                else:
                    break
            run = slice(i, j)
            if (j - i) >= need and (vis[other] | both)[run].mean() > 0.9 and j < n:
                unc = bool(both[max(i - 1, 0):i + 2].any() or both[max(j - 1, 0):j + 2].any())
                events.append(CoverEvent(eye, i, j, i / fps, j / fps, unc))
            i = j
    return sorted(events, key=lambda e: e.frame_on)


def _nasal_vertical(rot_xy: np.ndarray, eye: str) -> np.ndarray:
    """[nasal_x, up_y] من دوران (x يمين الصورة، y لأسفل) لعين eye."""
    out = np.empty_like(rot_xy)
    out[:, 0] = rot_xy[:, 0] if eye == "OD" else -rot_xy[:, 0]
    out[:, 1] = -rot_xy[:, 1]
    return out


def _med(arr: np.ndarray, i0: int, i1: int, min_valid: int):
    seg = arr[max(i0, 0):max(i1, 0)]
    seg = seg[~np.isnan(seg).any(1)]
    return None if len(seg) < min_valid else np.median(seg, 0)


def analyze_event(ev: CoverEvent, rot: dict, fps: float, pre=(0.6, 0.05), post=(0.35, 1.0), settle=(0.5, 1.0), first_s: float = 0.12,
                  min_valid: int = 5) -> dict:
    """rot[eye] = مصفوفة [n,2] من الدوران بدرجات المنشور (NaN حيث لا قياس). يرجع حركة العين الأخرى عند التغطية وحركة المغطاة عند الكشف."""
    fellow = "OS" if ev.eye == "OD" else "OD"
    nv = {e: _nasal_vertical(np.asarray(rot[e], float), e) for e in EYES}
    f = lambda s: int(round(s * fps))
    before = _med(nv[fellow], ev.frame_on - f(pre[0]), ev.frame_on - f(pre[1]), min_valid)
    after = _med(nv[fellow], ev.frame_on + f(post[0]), ev.frame_on + f(post[1]), min_valid)
    first = _med(nv[ev.eye], ev.frame_off, ev.frame_off + f(first_s), 3)
    settled = _med(nv[ev.eye], ev.frame_off + f(settle[0]), ev.frame_off + f(settle[1]), min_valid)
    return {"eye_covered": ev.eye, "t_on_s": ev.t_on_s, "t_off_s": ev.t_off_s,
            "cover_move_fellow": None if before is None or after is None else (after - before).tolist(),          # [nasal, up] للعين الأخرى
            "uncover_move_covered": None if first is None or settled is None else (settled - first).tolist()}     # [nasal, up] للمغطاة بعد الكشف


def aggregate_events(analyses: list[dict], max_spread_pd: float = 5.0) -> dict:
    """يجمع أحداث التغطية: لكل عين وكل علامة (ظاهر/كامن) وسيط حركة **الأحداث المتوافقة** [nasal, up]. الحدث الشاذ (بعيد عن الوسيط أكثر من max_spread_pd:
    حركة رأس، يد، رمش طويل) يُستثنى ويُسجَّل، فلا يفسد حدث واحد شاذ بقية الأحداث المتسقة؛ ولا يُقبل الوسيط إن لم تتفق أغلبية الأحداث (انظر cover_rules)."""
    out = {"manifest": {}, "latent": {}}
    for kind, key, who in (("manifest", "cover_move_fellow", "fellow"), ("latent", "uncover_move_covered", "covered")):
        groups: dict[str, list] = {}
        for a in analyses:
            mv = a[key]
            eye = a["eye_covered"] if who == "covered" else ("OS" if a["eye_covered"] == "OD" else "OD")
            if mv is not None:
                groups.setdefault(eye, []).append(mv)
        for eye, mvs in groups.items():
            m = np.array(mvs)
            med0 = np.median(m, 0)
            inl = np.hypot(*(m - med0).T) <= max_spread_pd
            keep = m[inl] if inl.any() else m
            med = np.median(keep, 0)
            out[kind][eye] = {"median": med.tolist(), "n_events": len(mvs), "n_inliers": int(inl.sum()),
                              "spread": float(np.hypot(*(keep - med).T).max()), "outliers": [mvs[i] for i in np.flatnonzero(~inl)]}
    return out
