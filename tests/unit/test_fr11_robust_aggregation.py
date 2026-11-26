import numpy as np
import pytest

from core.aggregation.robust import InsufficientFrames, robust_mean_ci, robust_mean_ci_2d


def test_fr11_outliers_are_rejected_and_reported():
    rng = np.random.default_rng(1)
    x = rng.normal(10.0, 0.1, 600)
    x[::20] += rng.uniform(5, 9, 30)                    # 5% شاذة أحادية الجانب
    r = robust_mean_ci(x)
    assert abs(r.mean - 10.0) < 0.03 and 0.03 < r.rejected_fraction < 0.1
    assert r.ci95[0] < 10.0 < r.ci95[1] and r.n_used + int(round(r.rejected_fraction * r.n_total)) == r.n_total
    assert abs(x.mean() - 10.0) > 0.1                   # المتوسط العادي انحاز فعلاً


def _ar1(rng, n, rho, sd=1.0):
    e = rng.normal(0, sd * np.sqrt(1 - rho ** 2), n)
    x = np.empty(n); x[0] = rng.normal(0, sd)
    for i in range(1, n):
        x[i] = rho * x[i - 1] + e[i]
    return x


@pytest.mark.parametrize("rho,min_cov", [(0.0, 0.92), (0.8, 0.88)])
def test_fr11_ci_coverage_iid_and_autocorrelated(rho, min_cov):
    rng = np.random.default_rng(7)
    hit = 0
    trials = 400
    for _ in range(trials):
        r = robust_mean_ci(_ar1(rng, 300, rho) + 5.0)
        hit += r.ci95[0] <= 5.0 <= r.ci95[1]
    assert hit / trials >= min_cov, hit / trials


def test_fr11_autocorrelation_widens_the_interval():
    rng = np.random.default_rng(3)
    a = robust_mean_ci(rng.normal(0, 1, 500))
    b = robust_mean_ci(_ar1(rng, 500, 0.9))
    assert b.n_eff < 0.3 * a.n_eff
    assert (b.ci95[1] - b.ci95[0]) > 1.5 * (a.ci95[1] - a.ci95[0])


def test_fr11_too_few_frames_raises_instead_of_answering():
    with pytest.raises(InsufficientFrames):
        robust_mean_ci(np.ones(10))
    x = np.concatenate([np.zeros(20), np.full(5, 1000.0)])
    with pytest.raises(InsufficientFrames):
        robust_mean_ci(x)


def test_fr11_constant_and_nan_inputs():
    r = robust_mean_ci(np.concatenate([np.full(100, 3.0), [np.nan]]))
    assert r.mean == 3.0 and r.n_total == 100


def test_fr11_is_deterministic():
    rng = np.random.default_rng(5)
    x = rng.normal(0, 1, 400)
    assert robust_mean_ci(x) == robust_mean_ci(x)


def test_fr11_2d_uses_joint_inlier_mask():
    rng = np.random.default_rng(6)
    v = rng.normal([1.0, -2.0], 0.05, (500, 2))
    v[10] = [1.0, 50.0]                                  # شذوذ في محور واحد يُسقط الإطار كله
    mx, my = robust_mean_ci_2d(v)
    assert mx.n_used == my.n_used == 499 and abs(my.mean + 2.0) < 0.02
