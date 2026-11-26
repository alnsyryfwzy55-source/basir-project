import csv
import numpy as np
from training import ptosis_bias_fit as pb


def _csv(tmp_path, n=600, informative_cover=True):
    rng = np.random.default_rng(0)
    p = tmp_path / "e.csv"
    with open(p, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["group", "mrd_manual", "mrd_known", "cover_pred"])
        for i in range(n):
            y = rng.uniform(1, 5)
            cov = float(np.clip(0.5 - 0.09 * y + rng.normal(0, 0.03), 0, 1)) if informative_cover else float(rng.uniform(0, .5))
            w.writerow([f"g{i // 2}", y, y + rng.normal(0, 0.45), cov])
    return str(p)


def test_fr12_bias_fit_cover_helps_only_when_informative(tmp_path):
    r = pb.run(_csv(tmp_path), folds=5)
    assert r["calibrated_mrd_plus_cover"]["sd"] < r["raw"]["sd"] * 0.8
    r2 = pb.run(_csv(tmp_path, informative_cover=False), folds=5)
    assert r2["calibrated_mrd_plus_cover"]["sd"] > r2["raw"]["sd"] * 0.9      # لا مكسب مزيف بلا معلومة


def test_fr12_bias_fit_reports_too_few_rows(tmp_path):
    assert "error" in pb.run(_csv(tmp_path, n=10))
