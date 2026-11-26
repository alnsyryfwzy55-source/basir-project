import cv2
import numpy as np

from bench.head_pose_eval import evaluate
from core.perception.head_pose import HeadPose


class Fake:
    def __init__(self, poses): self.poses, self.i = poses, 0
    def estimate(self, img):
        p = self.poses[self.i]; self.i += 1
        return p


def test_head_pose_eval_counts_no_face_in_denominator_and_reports_errors(tmp_path):
    for n in "abc":
        cv2.imwrite(str(tmp_path / f"{n}.png"), np.zeros((8, 8, 3), np.uint8))
    rows = [{"image": "a.png", "yaw": "0", "pitch": "0", "roll": "0"}, {"image": "b.png", "yaw": "10", "pitch": "5", "roll": "-3"},
            {"image": "c.png", "yaw": "0", "pitch": "0", "roll": "0"}]
    res = evaluate(rows, Fake([HeadPose(1, -2, 3), HeadPose(8, 5, -1), None]), tmp_path)
    assert res["n_images"] == 3 and res["no_face"] == 1 and abs(res["no_face_fraction"] - 1 / 3) < 1e-9
    assert res["abs_err_yaw_deg"]["n"] == 2 and abs(res["abs_err_yaw_deg"]["max"] - 2.0) < 1e-9 and abs(res["abs_err_roll_deg"]["max"] - 3.0) < 1e-9
