"""فحص ما بعد التصوير: هل الفيديو الملتقط بالإعدادات المطلوبة للمرحلة 0؟ (دقة، سرعة فعلية، مدة، فقد، HDR)

    python -m bench.check_video_settings VIDEO.mp4 [--min-seconds 60]

يقرأ بيانات الفيديو والطوابع الزمنية لكل إطار عبر ffprobe، ولا يحلل الصورة (التحليل في noise_floor / analyze_two_discs).
الحدود من بوابة المرحلة 0 في docs/specification.md: 3840x2160، سرعة فعلية >= 59 إطاراً/ث، مفقود <= 1%، مدة 60 ث.
معدل البت وترميز HEVC تُبلَّغ كتحذير لا كفشل (المواصفات: «أعلى معدل يسمح به الهاتف»).
ثبات السطوع يُبلَّغ كمعلومة بلا حكم، فلا عتبة مجمّدة له ولا يمكن إثبات قفل التعريض من الفيديو وحده.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from dataclasses import asdict, dataclass, field

GATE_W, GATE_H = 3840, 2160
GATE_MIN_FPS = 59.0
GATE_MAX_LOST_FRACTION = 0.01
GAP_FACTOR = 1.5
HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}


@dataclass
class VideoCheck:
    width: int
    height: int
    codec: str
    bitrate_mbps: float | None
    duration_s: float
    frames: int
    actual_fps: float
    lost_frames: int
    lost_fraction: float
    duplicate_timestamps: int
    color_transfer: str
    gates: dict
    warnings: list = field(default_factory=list)
    messages_ar: list = field(default_factory=list)
    passed: bool = False


def evaluate(info: dict, pts: list[float], min_seconds: float = 60.0) -> VideoCheck:
    """info: width,height,codec,bit_rate,color_transfer,rotation. pts: الطوابع الزمنية (ثواني) لكل إطار مرتبة."""
    if len(pts) < 2:
        raise ValueError("need at least 2 frames")
    w, h = int(info["width"]), int(info["height"])
    if abs(int(info.get("rotation", 0))) in (90, 270):
        w, h = h, w
    long_side, short_side = max(w, h), min(w, h)
    dts = [b - a for a, b in zip(pts, pts[1:])]
    dups = sum(1 for d in dts if d <= 0)
    pos = [d for d in dts if d > 0]
    nominal = statistics.median(pos)
    lost = sum(max(round(d / nominal) - 1, 0) for d in pos if d > GAP_FACTOR * nominal)
    span = pts[-1] - pts[0] + nominal   # المدة تشمل الإطار الأخير (n إطاراً × فترة الإطار)
    fps = (len(pts) - 1) / (pts[-1] - pts[0]) if pts[-1] > pts[0] else 0.0
    lost_frac = lost / (len(pts) + lost)
    br = info.get("bit_rate")
    br_mbps = float(br) / 1e6 if br else None
    transfer = info.get("color_transfer") or ""
    gates = {
        "resolution_3840x2160": long_side == GATE_W and short_side == GATE_H,
        "fps_ge_59": fps >= GATE_MIN_FPS,
        "lost_frames_le_1pct": lost_frac <= GATE_MAX_LOST_FRACTION,
        f"duration_ge_{int(min_seconds)}s": span >= min_seconds,
        "hdr_off": transfer not in HDR_TRANSFERS,
        "no_duplicate_timestamps": dups == 0,
    }
    warn, ar = [], []
    if not gates["resolution_3840x2160"]:
        ar.append(f"الدقة {long_side}x{short_side} وليست 3840x2160: اختر 4K في إعدادات الفيديو")
    if not gates["fps_ge_59"]:
        ar.append(f"السرعة الفعلية {fps:.1f} إطاراً/ث (المطلوب 59 أو أكثر): اختر 60 fps")
    if not gates["lost_frames_le_1pct"]:
        ar.append(f"إطارات مفقودة {lost_frac:.1%}: قد يكون الهاتف سخن أو الذاكرة ممتلئة")
    if not gates[f"duration_ge_{int(min_seconds)}s"]:
        ar.append(f"المدة {span:.1f} ث وليست {int(min_seconds)} ث: سجّل دقيقة كاملة")
    if not gates["hdr_off"]:
        ar.append("HDR مفعّل: أوقفه (يغيّر الألوان والحواف)")
    if not gates["no_duplicate_timestamps"]:
        ar.append(f"طوابع زمنية مكررة ({dups}): الملف غير سليم")
    codec = info.get("codec", "")
    if codec != "hevc":
        warn.append(f"الترميز {codec} وليس HEVC (المواصفات تفضّل HEVC)؛ يقبل إن كان الهاتف لا يدعمه، ويُسجَّل في التقرير")
    if br_mbps is not None and br_mbps < 80:
        warn.append(f"معدل البت {br_mbps:.0f} ميغابت/ث أقل من 80؛ المطلوب أعلى معدل يسمح به الهاتف (يُسجَّل)")
    ok = all(gates.values())
    if ok:
        ar.append("الفيديو يطابق إعدادات المرحلة 0. لا يثبت هذا قفل التعريض والتركيز، فهذا يحتاج سجل إطارات أو قراراً (انظر الأسئلة المفتوحة).")
    return VideoCheck(w, h, codec, br_mbps, span, len(pts), fps, lost, lost_frac, dups, transfer, gates, warn, ar, ok)


def probe(path: str) -> tuple[dict, list[float]]:
    j = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,codec_name,bit_rate,color_transfer:stream_side_data=rotation:stream_tags=rotate",
         "-of", "json", path], capture_output=True, text=True, check=True).stdout)
    s = j["streams"][0]
    rot = 0
    for sd in s.get("side_data_list", []):
        if "rotation" in sd:
            rot = int(sd["rotation"])
    rot = rot or int(s.get("tags", {}).get("rotate", 0) or 0)
    pk = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time",
                         "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout
    pts = sorted(float(x.strip(",")) for x in pk.split() if x.strip(",") not in ("", "N/A"))
    info = {"width": s["width"], "height": s["height"], "codec": s.get("codec_name", ""), "bit_rate": s.get("bit_rate"),
            "color_transfer": s.get("color_transfer", ""), "rotation": rot}
    if info["bit_rate"] is None:  # بعض الحاويات لا تذكره في الدفق: نقدّره من الحجم والمدة
        import os
        span = (pts[-1] - pts[0]) if len(pts) > 1 else 0
        if span > 0:
            info["bit_rate"] = os.path.getsize(path) * 8 / span
    return info, pts


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--min-seconds", type=float, default=60.0)
    a = ap.parse_args(argv)
    info, pts = probe(a.video)
    r = evaluate(info, pts, a.min_seconds)
    print(json.dumps(asdict(r), indent=1, ensure_ascii=False))
    print("\n".join(("✔ " if r.passed else "✘ ") + m for m in r.messages_ar))
    for w in r.warnings:
        print("! " + w)
    return 0 if r.passed else 1


if __name__ == "__main__":
    sys.exit(main())
