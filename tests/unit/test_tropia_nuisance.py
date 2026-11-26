import numpy as np

from bench import tropia_nuisance as tn
from core.decision.tropia_rules import load_cfg


def test_common_fixation_offset_drives_false_refer_in_legacy_rule():
    cfg = load_cfg()
    rng = np.random.default_rng(0)
    base = dict(mu_kappa=3.5, sd_inter=1.0, sd_ratio=0.2, sd_c=2.0)
    none = tn.decide_legacy(tn.population(800, rng, sd_v=0.0, **base), cfg)["refer"]
    some = tn.decide_legacy(tn.population(800, rng, sd_v=6.0, **base), cfg)["refer"]
    assert none < 0.05 and some > 0.25                                   # بلا انزياح تثبيت مشترك لا إنذار؛ بانزياح 6 درجات منشور يكثر الإنذار الكاذب


def test_adr26_rule_is_robust_to_version_offset_and_more_sensitive():
    cfg = load_cfg()
    rng = np.random.default_rng(1)
    kw = dict(mu_kappa=3.5, sd_inter=1.0, sd_ratio=0.2, sd_v=3.0, sd_c=2.0)
    normals = tn.population(800, rng, **kw)
    assert tn.decide_current(normals, cfg)["refer"] < 0.10 < tn.decide_legacy(normals, cfg)["refer"]
    pos = tn.population(600, rng, **kw, t_pd=20)
    assert tn.decide_current(pos, cfg)["refer"] > tn.decide_legacy(pos, cfg)["refer"]
    assert tn.decide_current(pos, cfg)["normal"] < tn.decide_legacy(pos, cfg)["normal"]                # أقل فوات «طبيعي» لحول حقيقي
