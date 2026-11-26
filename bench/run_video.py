"""تشغيل الخط الكامل على فيديو: إطارات ← قياسات ← تحليل الجلسة (حول ظاهر، تغطية، اتجاهات تسعة، حدقة، رأرأة، تقارب).

    python -m bench.run_video video.mp4 --weights model_best.pt [--steps steps.json] [--px-per-mm 40] [--stride 1] [--no-pupil] [--out out_dir]

steps.json: قائمة {"name","t_start_s","t_end_s",...} (انظر core/modules/session_analysis.py). بدونه تُعدّ الجلسة كلها «primary_gaze» (حول ظاهر وحدقة ورأرأة فقط).
المخرجات: frames.jsonl (سجل لكل إطار) وresults.json. **نموذج أولي بحثي، المعايرة اصطناعية، وليس تشخيصاً.** يُقسم الإطار عند المنتصف (يسار الصورة = OD).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Callable

from core.io.video_frames import process_video
from core.modules.session_analysis import analyze_session, auto_steps

NOTE = "research prototype; synthetic Hirschberg calibration; not a diagnosis"


def run(video: str, label_fn: Callable, out: Path, steps: list[dict] | None = None, px_per_mm: float | None = None, stride: int = 1,
        with_pupil: bool = True, max_frames: int | None = None, progress: bool = False, workers: int = 1, label_factory: Callable | None = None, on_progress: Callable | None = None) -> dict:
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    status: dict = {}
    records, fps, ppm = process_video(video, label_fn, px_per_mm, stride, max_frames, with_pupil, progress, status=status, workers=workers, label_factory=label_factory, on_progress=on_progress)
    with open(out / "frames.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    t_end = records[-1]["t_ms"] / 1000.0 + 1.0 / fps
    source = "file"
    if steps:
        used_steps = steps
    else:
        used_steps, evs = auto_steps(records)
        source = "auto_from_detected_cover_events" if evs else "default_whole_video_as_primary_gaze"
    res = analyze_session(records, used_steps)
    res.update(video=Path(video).name, video_fps=fps, stride=stride, steps_used=used_steps, steps_source=source,
               frames_measured=len(records), partial=bool(status.get("interrupted")), frames_expected=status.get("frames_expected"), frames_ok={e: sum(1 for r in records if r[e]["ok"]) for e in ("OD", "OS")}, note=NOTE)
    (out / "results.json").write_text(json.dumps(res, indent=1, ensure_ascii=False, default=float), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--weights", required=True); ap.add_argument("--steps", type=Path)
    ap.add_argument("--px-per-mm", type=float); ap.add_argument("--stride", type=int, default=1); ap.add_argument("--max-frames", type=int)
    ap.add_argument("--workers", type=int, default=None, help="عدد العمليات المتوازية (افتراضي: نوى الحاسوب − 1، حتى 6)")
    ap.add_argument("--fast", action="store_true", help="معالجة إطار من كل اثنين (30 إطاراً/ث): نصف الزمن؛ يكفي للحول والتغطية والرأرأة حتى 8 هرتز")
    ap.add_argument("--no-pupil", action="store_true"); ap.add_argument("--out", type=Path, default=Path("video_out"))
    a = ap.parse_args()
    from core.perception.onnx_segmenter import load_segmenter
    seg = load_segmenter(a.weights)
    steps = json.loads(a.steps.read_text(encoding="utf-8")) if a.steps else None
    from core.io.video_frames import default_workers, labels_factory
    stride = max(a.stride, 2) if a.fast else a.stride
    workers = a.workers or default_workers()
    r = run(a.video, seg.labels, a.out, steps, a.px_per_mm, stride, not a.no_pupil, a.max_frames, progress=True, workers=workers, label_factory=labels_factory(a.weights))
    print(f"{'⚠ نتيجة جزئية (أُوقف يدوياً) | ' if r['partial'] else ''}frames measured: {r['frames_measured']} | ok per eye: {r['frames_ok']} | scale: {r['px_per_mm']} px/mm | fps: {r['fps_effective']}")
    for k, v in r["modules"].items():
        d = v.get("decision") or v.get("skipped") or ("break at %.0f mm (%s)" % (v["distance_mm"], v["eye"]) if v.get("break_found") else "n/a")
        print(f"  {k}: {d}")
