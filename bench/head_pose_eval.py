"""تقييم مقدّر وضعية الرأس على مجموعة بحقيقة مرجعية (CSV: image,yaw,pitch,roll بالدرجات بنفس اتفاقية core/perception/head_pose.py).

    EYE_FACE_LANDMARKER_TASK=/path/face_landmarker.task python -m bench.head_pose_eval labels.csv --out reports/head_pose_eval.json

يحوّل المستخدم تسميات مجموعته (AFLW2000-3D وBIWI وغيرها، وهي محجوبة عن بيئة التطوير) إلى هذا CSV ويتحقق من اتفاقية الإشارات قبل الحكم.
المخرج: خطأ مطلق (وسيط، مئين 95، أقصى) لكل زاوية، ونسبة الوجوه غير المكتشفة (غير حاسم) ولا تُحذف من المقام.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np

from core.perception.head_pose import HeadPoseEstimator


def evaluate(rows: list[dict], estimator, root: Path = Path(".")) -> dict:
    errs = {"yaw": [], "pitch": [], "roll": []}
    missing = 0
    for r in rows:
        img = cv2.imread(str(root / r["image"]), cv2.IMREAD_COLOR)
        if img is None:
            raise FileNotFoundError(r["image"])
        pose = estimator.estimate(img)
        if pose is None:
            missing += 1
            continue
        for k, v in (("yaw", pose.yaw_deg), ("pitch", pose.pitch_deg), ("roll", pose.roll_deg)):
            errs[k].append(abs(v - float(r[k])))
    s = lambda a: {"n": len(a), "median": float(np.median(a)), "p95": float(np.percentile(a, 95)), "max": float(np.max(a))} if a else None
    return {"n_images": len(rows), "no_face": missing, "no_face_fraction": missing / len(rows) if rows else None,
            **{f"abs_err_{k}_deg": s(v) for k, v in errs.items()}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("labels"); ap.add_argument("--root", default="."); ap.add_argument("--out", default="reports/head_pose_eval.json")
    a = ap.parse_args(argv)
    model = os.environ.get("EYE_FACE_LANDMARKER_TASK")
    if not model:
        sys.exit("set EYE_FACE_LANDMARKER_TASK to the face_landmarker.task path (see core/perception/head_pose.py MODEL_URL)")
    rows = list(csv.DictReader(open(a.labels, newline="", encoding="utf-8")))
    res = evaluate(rows, HeadPoseEstimator(model), Path(a.root))
    Path(a.out).parent.mkdir(parents=True, exist_ok=True); Path(a.out).write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
