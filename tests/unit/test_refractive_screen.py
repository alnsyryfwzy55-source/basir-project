import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from bench import va_simulation as sim
from core.decision.refractive_rules import decide_refractive, load_cfg
from core.report.plain_text import va_summary
from core.visual_acuity.snellen import decimal_acuity, snellen6
from tools.va_server import make_server


def R(lm, w=0.05, limit=None):
    return {"logmar": lm, "ci95": [lm - w, lm + w], "n_trials": 25, "limit": limit}


def test_snellen_mapping_matches_clinic_cards():
    assert snellen6(0.0) == "6/6" and snellen6(0.18) == "6/9" and snellen6(0.3) == "6/12" and snellen6(1.0) == "6/60"
    assert decimal_acuity(0.0) == 1.0 and decimal_acuity(0.3) == 0.5


def test_refractive_decisions():
    cfg = load_cfg()
    assert decide_refractive(R(0.5), R(0.1), cfg)["decision"] == "likely_refractive"
    assert decide_refractive(R(0.0), R(0.0), cfg)["decision"] == "no_signal"
    assert decide_refractive(R(0.6), R(0.55), cfg)["decision"] == "not_explained"
    assert decide_refractive(R(0.25), R(0.15), cfg)["decision"] == "inconclusive"           # تحسن 0.10 دون العتبة وحدة حدّية
    assert decide_refractive(R(0.4), None, cfg)["decision"] == "inconclusive"
    assert decide_refractive(R(1.3, limit="ceiling"), R(0.5), cfg)["decision"] == "inconclusive"
    assert decide_refractive(R(-0.4, limit="floor"), R(-0.4, limit="floor"), cfg)["decision"] == "no_signal"


def test_refractive_detection_under_estimator_noise():
    rng = np.random.default_rng(5)
    cfg = load_cfg()
    hit = false_alarm = 0
    n = 40
    for _ in range(n):
        base = rng.uniform(0.35, 0.8)
        r1, _ = sim.run_eye(base, rng)
        r2, _ = sim.run_eye(base - 0.4, rng)                  # تحسن حقيقي 0.4 (4 أسطر) بالثقب
        hit += decide_refractive(r1, r2, cfg)["decision"] == "likely_refractive"
        r3, _ = sim.run_eye(base, rng)
        r4, _ = sim.run_eye(base, rng)                        # لا تحسن
        false_alarm += decide_refractive(r3, r4, cfg)["decision"] == "likely_refractive"
    assert hit / n >= 0.85                                  # تحسن 4 أسطر: يُكشف في الأغلب (0.3 ← نحو 57% فقط: القاعدة محافظة بحد الثقة)
    assert false_alarm / n <= 0.05                          # بلا تحسن حقيقي: إنذار كاذب نادر


def test_va_summary_wording():
    res = {"results": {"OD": R(0.18), "OS": R(0.18)}, "decision": {"decision": "normal", "OD": {"decision": "normal", "reasons": []}, "OS": {"decision": "normal", "reasons": []}},
           "wears_correction": True,
           "refractive": {"OD": {"decision": "likely_refractive", "plain_logmar": 0.5, "pinhole_logmar": 0.1, "reasons": []}, "OS": {"decision": "no_signal", "plain_logmar": 0.18, "pinhole_logmar": 0.18, "reasons": []}}}
    s = va_summary(res)
    assert s["overall"]["level"] == "ok" and "6/9" in s["items"][0]["value"] and "بالنظارة" in s["items"][0]["message"]
    assert any("انكساري" in i["message"] for i in s["items"]) and s["notes"]


def test_server_pinhole_session_runs_to_a_result(tmp_path: Path):
    srv = make_server(0, tmp_path, seed=3, oracle=True)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(path, body=None):
        r = urllib.request.Request(base + path, data=None if body is None else json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(r) as x:
            return x.read()
    try:
        assert json.loads(call("/api/start", {"distance_mm": 4000, "px_per_mm": 3.6, "screen_w_px": 1920, "screen_h_px": 1080, "pinhole": True, "wears_correction": True}))["ok"]
        rng = np.random.default_rng(1)
        phases = 0
        for _ in range(400):
            t = json.loads(call("/api/trial"))
            if t["state"] == "switch":
                phases += 1
                call("/api/ready", {})
            elif t["state"] == "finished":
                break
            else:
                call("/api/answer", {"dir": t["orientation"] if rng.random() < 0.9 else "none", "rt_ms": 700})
        res = json.loads(call("/api/trial"))["result"]
        assert phases == 3 and set(res["results"]) == {"OD", "OS", "OD_ph", "OS_ph"} and set(res["refractive"]) == {"OD", "OS"}
        assert res["wears_correction"] is True and res["summary"]["items"]
    finally:
        srv.shutdown()


# ---- النقطة البعيدة
def test_farpoint_recovers_noiseless_myopia_and_rejects_bad_inputs():
    from core.visual_acuity.farpoint import classify, fit_far_point
    fp, beta = 0.5, 0.1                                       # 2 D
    s = [1.5, 1.5, 3, 3, 6, 6]
    r = fit_far_point(s, [fp + beta * x for x in s])
    assert r["ok"] and abs(r["myopia_d"] - 2.0) < 1e-6 and r["sphere_d"] < 0
    assert fit_far_point([1.5, 3], [1, 1.1])["ok"] is False                       # قياسات قليلة
    assert fit_far_point(s, [1.0, 1.0, 0.8, 0.8, 0.6, 0.6])["ok"] is False           # الحرف الأكبر من مسافة أقرب: غير متسق
    assert fit_far_point(s, [0.05] * 6)["ok"] is False                             # نقطة بعيدة أقرب من 15 سم
    assert classify({"ok": False}) == "inconclusive"
    assert classify({"ok": True, "myopia_ci95": [1.0, 1.4]}) == "myopia"
    assert classify({"ok": True, "myopia_ci95": [0.0, 0.3]}) == "none"
    assert classify({"ok": True, "myopia_ci95": [0.3, 0.8]}) == "inconclusive"     # الفاصل يعبر الحد 0.5
    assert classify({"ok": True, "myopia_ci95": [6.5, 7.5]}) == "high"


def test_farpoint_simulation_accuracy_and_known_bias():
    from bench import farpoint_simulation as fs
    ok = fs.run(120, delta0=0.0)
    assert abs(ok["bias_D"]) < 0.15 and ok["within_0.5D"] >= 0.7        # النموذج صحيح: أخطاء ديوبتر صغيرة
    tol = fs.run(120, delta0=0.25)
    assert -0.35 < tol["bias_D"] < -0.1                                    # تسامح البؤرة يخفض التقدير بنحو ΔD0 (انحياز موثَّق)


def test_server_farpoint_png_and_estimate(tmp_path: Path):
    srv = make_server(0, tmp_path)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        png = urllib.request.urlopen(base + "/farpoint.png?px_per_mm=3.6&stroke_mm=3&o=up").read()
        assert png[:4] == b"\x89PNG"
        try:
            urllib.request.urlopen(base + "/farpoint.png?px_per_mm=3.6&stroke_mm=900&o=up")
            raise AssertionError("must reject")
        except urllib.error.HTTPError as e:
            assert e.code == 400
        body = {"OD": {"sizes_mm": [1.5, 1.5, 3, 3, 6, 6], "dist_cm": [66, 68, 72, 70, 84, 86]}}
        r = urllib.request.urlopen(urllib.request.Request(base + "/api/farpoint", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}))
        res = json.loads(r.read())["OD"]
        assert res["ok"] and 1.2 < res["myopia_d"] < 1.8 and "تقدير أولي" in res["summary"]["message"]
        assert b"farpoint.png" in urllib.request.urlopen(base + "/farpoint").read()
    finally:
        srv.shutdown()
