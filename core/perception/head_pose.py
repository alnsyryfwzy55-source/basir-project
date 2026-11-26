"""تقدير وضعية الرأس (FR-10) بمعالم الوجه من MediaPipe FaceLandmarker (مصفوفة التحويل الوجهية 4×4).

التعريف (المحقَّق تجريبياً): yaw وpitch وroll بالدرجات من مصفوفة الدوران R بترتيب YXZ:
    R = Ry(yaw) · Rx(pitch) · Rz(roll)
yaw = atan2(R02, R22)، pitch = -asin(R12)، roll = atan2(R10, R11).
اتفاقية الإشارات كما تعطيها MediaPipe؛ حُقّق منها: (1) دوران الصورة داخل المستوى بزاوية α عكس عقارب الساعة (cv2 موجب) يزيد roll بنحو α
(الخطأ ≤ 1.3° على صورة وجه حقيقية واحدة، α ∈ ±20°)، (2) قلب الصورة أفقياً يعكس إشارة roll ويبقي pitch. **لا حقيقة مرجعية للميلان خارج المستوى
(yaw/pitch)**: مجموعات الوضعية العامة (AFLW2000-3D وBIWI و300W-LP) محجوبة عن بيئتي، فدقتهما غير مقيسة. يرجع None إن لم يُكتشف وجه (غير حاسم).
نموذج التقسيم/المعالم (Apache-2.0، Google) يُنزَّل ولا يُلتزَم في المستودع: انظر MODEL_URL وMODEL_SHA256.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
import yaml

MODEL_URL = "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task"
MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff"
_CFG = Path(__file__).resolve().parents[2] / "configs" / "pipeline_v1.yaml"


@dataclass(frozen=True)
class HeadPose:
    yaw_deg: float
    pitch_deg: float
    roll_deg: float


def euler_from_matrix(m: np.ndarray) -> HeadPose:
    m = np.asarray(m, float)
    r = m[:3, :3]
    det = np.linalg.det(r)
    if det <= 0:
        raise ValueError("not a proper rotation (non-positive determinant)")
    r = r / np.cbrt(det)                                   # إزالة أي مقياس مضمَّن في المصفوفة
    return HeadPose(float(np.degrees(np.arctan2(r[0, 2], r[2, 2]))),
                    float(np.degrees(-np.arcsin(np.clip(r[1, 2], -1.0, 1.0)))),
                    float(np.degrees(np.arctan2(r[1, 0], r[1, 1]))))


def max_abs_limit() -> float:
    return float(yaml.safe_load(_CFG.read_text(encoding="utf-8"))["head_pose"]["max_abs_deg"])


def exceeds_limit(pose: HeadPose | None, limit_deg: float | None = None) -> bool:
    """None (لا وجه) أو تجاوز أي زاوية للحدّ ← الإطار غير صالح للقياس (FR-06، قاعدة 16)."""
    if pose is None:
        return True
    lim = max_abs_limit() if limit_deg is None else limit_deg
    return max(abs(pose.yaw_deg), abs(pose.pitch_deg), abs(pose.roll_deg)) > lim


class HeadPoseEstimator:
    def __init__(self, model_path: str | Path):
        import mediapipe as mp
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision
        self._mp = mp
        opts = vision.FaceLandmarkerOptions(base_options=mpp.BaseOptions(model_asset_path=str(model_path)),
                                            output_facial_transformation_matrixes=True, num_faces=1)
        self._det = vision.FaceLandmarker.create_from_options(opts)

    def close(self) -> None:
        if getattr(self, "_det", None) is not None:
            self._det.close()
            self._det = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def estimate(self, bgr: np.ndarray) -> HeadPose | None:
        if bgr.ndim != 3 or bgr.shape[2] != 3:
            raise ValueError("expected a BGR image (H, W, 3)")
        rgb = np.ascontiguousarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        res = self._det.detect(self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb))
        if not res.facial_transformation_matrixes:
            return None
        return euler_from_matrix(np.array(res.facial_transformation_matrixes[0]))
