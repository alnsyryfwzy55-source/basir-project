"""تشخيص فيديو لا يُفتح: python -m tools.check_video video.mp4

يطبع: وجود الملف وحجمه، وهل يفتحه OpenCV (بأي واجهة)، والدقة وعدد الإطارات وfps والترميز، وزمن فك 5 إطارات، وهل الاحتياطي imageio-ffmpeg متاح."""
from __future__ import annotations

import sys
import time
from pathlib import Path

import cv2


def main(path: str) -> int:
    p = Path(path)
    print("المسار:", p.resolve())
    if not p.exists():
        print("✘ الملف غير موجود. المجلد الحالي:", Path.cwd()); return 1
    print("الحجم (ميغابايت):", round(p.stat().st_size / 1e6, 1))
    if p.stat().st_size == 0:
        print("✘ الملف فارغ: لم يكتمل النسخ من الهاتف"); return 1
    opened = None
    for name, b in (("FFMPEG", cv2.CAP_FFMPEG), ("افتراضي", cv2.CAP_ANY)):
        cap = cv2.VideoCapture(str(p), b)
        ok = cap.isOpened() and (cap.get(cv2.CAP_PROP_FPS) or 0) > 0
        print(f"OpenCV [{name}]:", "يفتح" if ok else "لا يفتح")
        if ok and opened is None:
            fourcc = int(cap.get(cv2.CAP_PROP_FOURCC)); code = "".join(chr((fourcc >> 8 * k) & 255) for k in range(4))
            print("  الدقة:", int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), "×", int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)), "| fps:", round(cap.get(cv2.CAP_PROP_FPS), 2),
                  "| إطارات:", int(cap.get(cv2.CAP_PROP_FRAME_COUNT)), "| ترميز:", code)
            t = time.time(); n = 0
            while n < 5 and cap.read()[0]:
                n += 1
            print(f"  فك {n} إطارات في {time.time() - t:.1f} ث")
            opened = name
        cap.release()
    try:
        import imageio_ffmpeg
        print("الاحتياطي imageio-ffmpeg: متاح", imageio_ffmpeg.get_ffmpeg_version())
    except ImportError:
        print("الاحتياطي imageio-ffmpeg: غير مثبّت (python -m pip install imageio-ffmpeg)")
    if opened is None:
        print("✘ OpenCV لا يفتح الفيديو. ثبّت imageio-ffmpeg ثم شغّل الأمر الأصلي: سيستعمل الاحتياطي تلقائياً."); return 2
    print("✔ يمكن معالجته"); return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]) if len(sys.argv) > 1 else "usage: python -m tools.check_video video.mp4")
