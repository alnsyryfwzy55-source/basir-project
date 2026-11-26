from core.decision.ptosis_rules import decide_ptosis, load_cfg
from core.modules.ptosis import LidMeasurement
import bench.ptosis_rule_analysis as pra

PPM = 30.0


def _lm(x):
    return LidMeasurement(True, "", mrd1_px=x * PPM, mrd1_mm=x)


def test_fr12_optional_empirical_uncertainty_keys_widen_interval():
    base = load_cfg()
    cand = {**base, "abs_sd_mm": 0.38, "asym_sd_mm": 0.36}
    # MRD1 1.8 mm: القاعدة القديمة تحيل، القاعدة التجريبية أكثر حذراً (لا تحيل بثقة)
    old = decide_ptosis(_lm(1.8), _lm(1.8), PPM, base)["decision"]
    new = decide_ptosis(_lm(1.8), _lm(1.8), PPM, cand)["decision"]
    assert old == "refer" and new in ("inconclusive", "normal")


def test_fr12_default_config_unchanged_without_keys():
    assert "abs_sd_mm" not in load_cfg()


def test_fr12_rule_analysis_runs_and_cuts_false_refer():
    r = pra.run(n=400, seed=1)["low_bias_0.43_noise_x1.0"]
    assert r["adr27_uncertainty"]["healthy"]["refer"] < r["legacy"]["healthy"]["refer"]
