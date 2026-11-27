"""ADR-38: اختبارا رؤية الألوان وأمسلر. لوحات الألوان تُتحقق بمراقبين محاكَين (لون فقط، سطوع فقط، عمى أحمر/أخضر)، والقرارات بحدودها."""
import cv2
import numpy as np
import pytest

from core.decision.screen_rules import decide_amsler, decide_color
from core.report.plain_text import amsler_summary, color_summary
from core.screen_tests import color_plates as cp
from core.screen_tests.cvd import MATRICES, chroma_delta, delta_e, rgb_to_lab, simulate

SIZE = 480


def test_cvd_matrices_preserve_white_and_identity_delta_zero():
    for m in MATRICES.values():
        assert np.allclose(m.sum(1), 1.0, atol=1e-4)
    for k in MATRICES:
        assert np.allclose(simulate(np.array([255.0, 255, 255]), k), 255, atol=1)
    assert delta_e([120, 80, 40], [120, 80, 40]) == 0


@pytest.mark.parametrize("kind", ["strong", "subtle"])
def test_palettes_are_validated_by_simulation_for_many_seeds(kind):
    lo, hi, cap = cp.TARGET[kind]
    for seed in range(12):
        pal = cp.choose_palette(kind, np.random.default_rng(seed))
        assert lo <= pal["normal"] <= hi and pal["cvd"] <= cap and pal["dL"] <= 3.5, (kind, seed, pal)


def test_control_plate_is_visible_even_with_simulated_deficiency():
    pal = cp.choose_palette("control", np.random.default_rng(0))
    assert pal["dL"] > 40                                                          # فرق إضاءة كبير: يقرؤه الجميع


def _balanced_accuracy(img, dots, features, sigma=0.0, seed=0):
    """مراقب مثالي: يجمّع ألوان مراكز النقاط إلى مجموعتين بالميزات المعطاة ويقيس الدقة المتوازنة مقابل الرقم الحقيقي."""
    rgb = img[..., ::-1].astype(np.float64)
    lab = rgb_to_lab(rgb)
    feats = features(rgb, lab)
    f = np.array([feats[min(int(y), img.shape[0] - 1), min(int(x), img.shape[1] - 1)] for x, y, _r, _in in dots], np.float32)
    if sigma:
        f = f + np.random.default_rng(seed).normal(0, sigma, f.shape).astype(np.float32)     # ضجيج إدراكي لكل نقطة (حد التمييز البشري)
    truth = np.array([d[3] for d in dots])
    _c, labels, _ = cv2.kmeans(f, 2, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.1), 3, cv2.KMEANS_PP_CENTERS)
    labels = labels.ravel() == 1
    best = 0.0
    for pred in (labels, ~labels):
        best = max(best, ((pred & truth).sum() / max(truth.sum(), 1) + (~pred & ~truth).sum() / max((~truth).sum(), 1)) / 2)
    return best


def chroma(_rgb, lab):
    return lab[..., 1:]


def lightness(_rgb, lab):
    return lab[..., :1]


@pytest.mark.parametrize("kind,max_cvd", [("strong", 0.78), ("subtle", 0.72)])
def test_plates_readable_normally_but_far_less_by_simulated_red_green_deficiency(kind, max_cvd):
    """مراقب مثالي بضجيج إدراكي (σ=7 وحدة Lab): الرؤية الطبيعية تفرز الرقم تقريباً تماماً، وعمى الأحمر/الأخضر المحاكى قريب من الصدفة. ليس تحققاً بشرياً."""
    for seed in (3, 5, 8, 11):
        img, meta = cp.make_plate("57", kind, seed, SIZE, return_dots=True)
        assert meta["n_dots"] > 300
        normal = _balanced_accuracy(img, meta["dots"], chroma, sigma=7)
        assert normal >= 0.95, (kind, seed, normal)
        for cvd in ("deutan", "protan"):
            sim = simulate(img[..., ::-1].astype(np.float64), cvd)[..., ::-1].clip(0, 255).astype(np.uint8)
            acc = _balanced_accuracy(sim, meta["dots"], chroma, sigma=7)
            assert acc <= max_cvd and normal - acc >= 0.2, (kind, seed, cvd, acc)


def test_plates_cannot_be_read_by_brightness_alone():
    for kind in ("strong", "subtle"):
        img, meta = cp.make_plate("57", kind, 5, SIZE, return_dots=True)
        assert _balanced_accuracy(img, meta["dots"], lightness, sigma=7) <= 0.65


def test_plate_generation_is_deterministic_and_varies_with_seed():
    a, _ = cp.make_plate("38", "strong", 1, 320)
    b, _ = cp.make_plate("38", "strong", 1, 320)
    c, _ = cp.make_plate("38", "strong", 2, 320)
    assert np.array_equal(a, b) and not np.array_equal(a, c) and a.shape == (320, 320, 3)


def test_plan_has_control_first_unique_numbers_and_expected_kinds():
    plan = cp.plan_test(42)
    assert plan[0]["kind"] == "control" and len(plan) == 9
    assert [p["kind"] for p in plan].count("strong") == 3 and [p["kind"] for p in plan].count("subtle") == 5
    assert len({p["number"] for p in plan}) == 9 and all(10 <= int(p["number"]) <= 99 for p in plan)


def plan9():
    return [{"kind": "control", "number": "12"}] + [{"kind": "strong" if i < 3 else "subtle", "number": str(20 + i)} for i in range(8)]


def answers(n_right, control=True):
    plan = plan9()
    a = {0: "12" if control else "99"}
    for i in range(1, 9):
        a[i] = plan[i]["number"] if i <= n_right else "none"
    return a


def test_color_decision_thresholds_and_safety():
    p = plan9()
    assert decide_color(p, answers(8))["decision"] == "normal" and decide_color(p, answers(7))["decision"] == "normal"
    assert decide_color(p, answers(6))["decision"] == "inconclusive"
    assert decide_color(p, answers(5))["decision"] == "refer" and decide_color(p, answers(0))["decision"] == "refer"
    assert decide_color(p, answers(8, control=False))["decision"] == "inconclusive"          # التحكم فاشل ← لا «سليم» ولا «إحالة»
    assert decide_color(p, {0: "12", 1: p[1]["number"]})["decision"] == "inconclusive"       # غير مكتمل
    assert color_summary(decide_color(p, answers(8)))["overall"]["level"] == "ok"


def test_amsler_decision_rules():
    clean = {"marks": [], "answers": {}}
    assert decide_amsler({"OD": clean, "OS": clean}, 20)["decision"] == "normal"
    assert decide_amsler({"OD": clean}, 20)["decision"] == "inconclusive"                    # عين واحدة فقط
    assert decide_amsler({}, 20)["decision"] == "inconclusive"
    r = decide_amsler({"OD": {"marks": [[10, 10]], "answers": {}}, "OS": clean}, 20)
    assert r["decision"] == "refer" and r["eyes"]["OD"]["central_marks"] == 1
    assert decide_amsler({"OD": {"marks": [], "answers": {"no_center": True}}}, 20)["decision"] == "refer"
    s = amsler_summary(r)
    assert s["overall"]["level"] == "refer" and len(s["items"]) == 2


def test_fr17_near_acuity_session_at_40cm_is_accepted():
    """حدة البصر القريبة تبدأ بـ 40 سم؛ كان الخادم يرفض أي مسافة دون 1 م فتظهر رسالة حمراء ولا يبدأ الفحص."""
    from tools.va_server import Session
    s = Session(400.0, 15.7, (1440, 3040), seed=1)
    assert s.lo < s.hi and s.hi - s.lo >= 0.8
    import pytest
    with pytest.raises(ValueError):
        Session(100.0, 15.7, (1440, 3040), seed=1)
