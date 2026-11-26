"""من فيديو إلى سجل إطارات `frames.jsonl` بعقد المواصفات: لكل إطار وكل عين: حوف، لمعة، متجه (ملم)، قطر الحدقة، MRD1، وسبب الرفض.

كل إطار يُقسم عند المنتصف إلى نصفين (كما دُرِّب نموذج التقسيم: يسار الصورة = العين اليمنى OD). `label_fn(patch_bgr) -> labels` تُحقن (النموذج في الإنتاج، وبديل في الاختبار).
المقياس بكسل/ملم **ثابت للفيديو كله**: يُعطى (ملصق المعايرة) أو يُقدَّر من وسيط قطر القزحية السكاني في أول إطارات مقبولة (تقريبي ±4%)، فلا يتذبذب بين الإطارات.
أي فشل في إطار يُسجَّل `ok=False` بسبب مكتوب ولا يُوقف المعالجة. لا قياس يُخمَّن.
"""
from __future__ import annotations

import functools
import math
import multiprocessing as mp
import os
import sys
import time
from collections import deque
from pathlib import Path
from typing import Callable, Iterable

import cv2
import numpy as np

from core.geometry.eye_target import MeasureError
from core.geometry.limbus_mask import fit_limbus_from_labels
from core.geometry.pupil import fit_pupil
from core.modules.eye_frame import POPULATION_LIMBUS_RADIUS_MM, measure_eye
from core.modules.ptosis import measure_lids, measure_lids_relaxed

EYES = (("OD", 0), ("OS", 1))


def _open_cv(path):
    """يجرب FFmpeg أولاً (في ويندوز يفتح المسار الافتراضي MSMF غالباً HEVC/H.265 بلا ترميز فيفشل)، ثم الافتراضي."""
    for backend in (cv2.CAP_FFMPEG, cv2.CAP_ANY):
        cap = cv2.VideoCapture(str(path), backend)
        if cap.isOpened() and (cap.get(cv2.CAP_PROP_FPS) or 0) > 0:
            return cap
        cap.release()
    return None


def _iter_cv(cap, stride, max_frames):
    fps = cap.get(cv2.CAP_PROP_FPS)
    i, n = 0, 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if i % stride == 0:
                yield i, frame, fps
                n += 1
                if max_frames is not None and n >= max_frames:
                    break
            i += 1
    finally:
        cap.release()


def _iter_imageio(path, stride, max_frames):
    """احتياطي: ffmpeg مرفق بحزمة imageio-ffmpeg (يفك HEVC بلا تثبيت برنامج منفصل)؛ يطبّق دوران الهاتف تلقائياً."""
    import imageio_ffmpeg
    gen = imageio_ffmpeg.read_frames(str(path), pix_fmt="bgr24", bits_per_pixel=24)
    try:
        meta = next(gen)
        w, h = meta["size"]; fps = float(meta["fps"])
        if fps <= 0:
            raise ValueError("video reports no frame rate")
        i, n = 0, 0
        for buf in gen:
            if i % stride == 0:
                yield i, np.frombuffer(buf, np.uint8).reshape(h, w, 3).copy(), fps
                n += 1
                if max_frames is not None and n >= max_frames:
                    break
            i += 1
    finally:
        gen.close()


def iter_video_frames(path: str, stride: int = 1, max_frames: int | None = None):
    p = Path(path)
    if not p.exists():
        raise ValueError(f"video file not found: {p.resolve()} (current folder: {Path.cwd()}). Check the name and the folder.")
    if p.stat().st_size == 0:
        raise ValueError(f"video file is empty (0 bytes): {p}. The copy from the phone did not finish; copy it again.")
    cap = _open_cv(p)
    if cap is not None:
        yield from _iter_cv(cap, stride, max_frames)
        return
    try:
        import imageio_ffmpeg  # noqa: F401
    except ImportError as err:
        raise ValueError(f"OpenCV cannot decode {p.name} (probably HEVC/H.265 without a decoder on this PC). "
                         "Run once: python -m pip install imageio-ffmpeg   then repeat the command.") from err
    yield from _iter_imageio(p, stride, max_frames)


def split_halves(frame: np.ndarray):
    h, w = frame.shape[:2]
    return [frame[:, : w // 2], frame[:, w // 2:]]


def estimate_scale(frames: Iterable[np.ndarray], label_fn: Callable, n_needed: int = 15, max_tried: int = 120) -> float:
    """وسيط (متوسط نصفي محور الحوف الحر ÷ 5.9 ملم) على أول إطارات تنجح فيها العينان."""
    vals, tried = [], 0
    for fr in frames:
        tried += 1
        for p in split_halves(fr):
            try:
                vals.append(float(np.mean(fit_limbus_from_labels(label_fn(p)).axes)) / POPULATION_LIMBUS_RADIUS_MM)
            except MeasureError:
                pass
        if len(vals) >= 2 * n_needed or tried >= max_tried:
            break
    if len(vals) < 10:
        raise MeasureError("could not estimate the pixel scale: too few frames with a measurable limbus (provide --px-per-mm or a calibration sticker)")
    est = float(np.median(vals))
    if not (12.0 <= est <= 100.0):
        raise MeasureError(f"estimated scale {est:.1f} px/mm is implausible for an eye close-up (expected 12 to 100): check the segmentation/video framing or pass px_per_mm")
    return est


def measure_frame(frame: np.ndarray, label_fn: Callable, px_per_mm: float, with_pupil: bool = True) -> dict:
    rec = {"px_per_mm": px_per_mm, "frame_w": int(frame.shape[1])}
    for eye, idx in EYES:
        patch = split_halves(frame)[idx]
        gray = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
        labels = label_fn(patch)
        e = measure_eye(gray, labels, px_per_mm)
        r = {"ok": e.ok, "reason": e.reason, "blink": bool(e.quality.get("blink", False)), "limbus": e.limbus, "glint": e.glint,
             "vector_mm": e.vector_mm, "vector_px": e.vector_px, "limbus_spread_px": e.limbus_spread_px, "mrd1_mm": None, "mrd1_proxy": False, "pupil_mm": None, "pupil_reason": None}
        if e.ok:
            m = measure_lids(labels, e.glint, px_per_mm)
            if m.ok:
                r["mrd1_mm"] = m.mrd1_mm
        elif e.limbus is not None and e.reason.startswith("glint"):
            m = measure_lids_relaxed(labels, px_per_mm)
            if m.ok:
                r["mrd1_mm"], r["mrd1_proxy"] = m.mrd1_mm, True
        if with_pupil and e.limbus is not None:
            try:
                pf = fit_pupil(patch, e.limbus[:2], e.limbus[2:4], glint=e.glint)
                r["pupil_mm"] = pf.diameter_px / px_per_mm
            except MeasureError as err:
                r["pupil_reason"] = str(err)[:80]
        rec[eye] = r
    return rec


_W: dict = {}


def _make_labels(weights: str):
    from core.perception.onnx_segmenter import load_segmenter
    return load_segmenter(weights).labels


def labels_factory(weights) -> Callable:
    """مصنع قابل للنقل بين العمليات: كل عاملة تحمّل المقسّم بنفسها (لا يُنقل النموذج عبر pickle)."""
    return functools.partial(_make_labels, str(weights))


def default_workers() -> int:
    return max(1, min((os.cpu_count() or 2) - 1, 6))


def _init_worker(factory, px_per_mm, with_pupil):
    cv2.setNumThreads(1)                                    # عملية لكل نواة: لا تنافس خيوط OpenCV
    _W.update(fn=factory(), ppm=px_per_mm, pupil=with_pupil)


def _work(item):
    i, frame, fps = item
    rec = measure_frame(frame, _W["fn"], _W["ppm"], _W["pupil"])
    rec.update(frame=i, t_ms=int(round(1000.0 * i / fps)))
    return rec, fps


def _stream(path, stride, max_frames, label_fn, px_per_mm, with_pupil, workers, factory):
    """يُخرج (سجل، fps) بترتيب الإطارات نفسه سواء بعملية واحدة أو عدة عمليات (نتيجة مطابقة)."""
    frames = iter_video_frames(path, stride, max_frames)
    if workers <= 1:
        for i, frame, fps in frames:
            rec = measure_frame(frame, label_fn, px_per_mm, with_pupil)
            rec.update(frame=i, t_ms=int(round(1000.0 * i / fps)))
            yield rec, fps
        return
    if factory is None:
        raise ValueError("workers > 1 requires label_factory (see labels_factory)")
    ctx = mp.get_context("spawn")
    pool = ctx.Pool(workers, _init_worker, (factory, px_per_mm, with_pupil))
    window: deque = deque()
    try:
        for item in frames:
            window.append(pool.apply_async(_work, (item,)))
            if len(window) >= 2 * workers:                  # نافذة محدودة: لا تتكدس إطارات 14 ميغابايت في الذاكرة
                yield window.popleft().get()
        while window:
            yield window.popleft().get()
    finally:
        pool.terminate()
        pool.join()


def process_video(path: str, label_fn: Callable, px_per_mm: float | None = None, stride: int = 1, max_frames: int | None = None,
                  with_pupil: bool = True, progress: bool = False, progress_every: int = 10, status: dict | None = None,
                  workers: int = 1, label_factory: Callable | None = None, on_progress: Callable[[int, int | None], None] | None = None) -> tuple[list[dict], float, float]:
    """يرجع (سجلات الإطارات، fps الأصلي، المقياس المستعمل). t_ms من رقم الإطار الأصلي وfps الفيديو."""
    if px_per_mm is None:
        first = [f for _, f, _ in iter_video_frames(path, max_frames=120)]
        px_per_mm = estimate_scale(first, label_fn)
    interrupted = False
    records, fps_v = [], None
    total = None
    try:
        cap = cv2.VideoCapture(str(path))
        n_all = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0); cap.release()
        total = (n_all + stride - 1) // stride if n_all > 0 else None
        if total and max_frames:
            total = min(total, max_frames)
    except Exception:
        pass
    t0 = time.time()
    try:
        for rec, fps in _stream(path, stride, max_frames, label_fn, px_per_mm, with_pupil, workers, label_factory):
            fps_v = fps
            records.append(rec)
            if on_progress:
                on_progress(len(records), total)
            if progress and len(records) % progress_every == 0:
                el = time.time() - t0
                eta = f" | باقٍ نحو {el / len(records) * (total - len(records)) / 60:.0f} دقيقة" if total else ""
                print(f"  {len(records)}" + (f"/{total}" if total else "") + f" إطاراً | مضى {el / 60:.1f} دقيقة{eta}", file=sys.stderr, flush=True)
    except KeyboardInterrupt:                                           # إيقاف يدوي: نحتفظ بما قيس ونحلله (نتيجة جزئية معلَّمة)
        print(f"\nأُوقف يدوياً بعد {len(records)} إطاراً: تُحفظ النتائج الجزئية", file=sys.stderr, flush=True)
        interrupted = True
    if status is not None:
        status.update(interrupted=interrupted, frames_expected=total)
    if not records:
        raise ValueError("no frames were read from the video")
    return records, float(fps_v), float(px_per_mm)
