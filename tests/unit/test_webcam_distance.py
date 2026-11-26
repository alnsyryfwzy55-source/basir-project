import json
import threading
import urllib.request
from pathlib import Path

import numpy as np

from core.calibration import webcam_distance as W
from tools.va_server import make_server


def test_distance_formula_and_calibration_round_trip():
    f = W.focal_px(1280, 70.0)
    ipx = f * W.IRIS_MM / 600.0                                    # قزحية على 60 سم
    r = W.estimate([ipx] * 9, 1280)
    assert r["ok"] and abs(r["distance_mm"] - 600.0) < 1e-6
    f2 = W.calibrate_f([ipx] * 9, 600.0)
    assert abs(f2 - f) < 1e-6
    assert W.estimate([ipx * 0.8] * 9, 1280, f_px=f2)["calibrated"] and W.estimate([ipx] * 9, 1280, f_px=f2)["rel_unc"] < W.estimate([ipx] * 9, 1280)["rel_unc"]


def test_rejects_too_few_or_too_small_iris():
    assert W.estimate([10, 10], 1280)["ok"] is False
    far = W.estimate([5.0] * 9, 1280)                              # قزحية 5 بكسل: بعيد جداً
    assert far["ok"] is False and "iris too small" in far["reason"]
    assert 1200 < W.max_reliable_distance_mm(1280) < 1500           # المدى الموثوق نحو 1.3 م عند 720p


def test_error_grows_with_distance_and_is_bounded_near():
    rng = np.random.default_rng(0)
    errs, fails = {}, {}
    for d in (400, 600, 1000, 1300):
        f = W.focal_px(1280, 70.0)
        e = []
        for _ in range(300):
            iris_true = 11.7 * (1 + rng.normal(0, W.IRIS_REL_SD))                # قزحية هذا الشخص
            px = f * iris_true / d
            samples = px + rng.normal(0, W.PIXEL_NOISE, 9)
            r = W.estimate(samples, 1280, hfov_deg=70.0 * (1 + rng.normal(0, 0.03)))     # زاوية حقيقية قريبة من الافتراض
            if r["ok"]:
                e.append((r["distance_mm"] - d) / d)
            else:
                fails[d] = fails.get(d, 0) + 1
        errs[d] = float(np.std(e))
    assert errs[400] < 0.07 and errs[1000] > errs[400]                # خطأ نسبي صغير قريباً ويكبر مع المسافة
    assert fails.get(1300, 0) > 30 and fails.get(400, 0) == 0         # عند حد المدى (قزحية نحو 8 بكسل) كثيراً ما يُرفض التقدير


def test_server_serves_vendor_safely_and_distance_api(tmp_path: Path):
    v = tmp_path / "v"
    (v / "mediapipe").mkdir(parents=True)
    (v / "mediapipe" / "a.mjs").write_text("export const x=1")
    srv = make_server(0, tmp_path)
    srv.RequestHandlerClass  # noqa
    from tools.va_server import VAApi
    api = VAApi(tmp_path, vendor_dir=v)
    code, body, ct = api.handle("GET", "/vendor/mediapipe/a.mjs")
    assert code == 200 and ct == "text/javascript"
    assert api.handle("GET", "/vendor/../secret")[0] == 404 and api.handle("GET", "/vendor/mediapipe/none.mjs")[0] == 404
    f = W.focal_px(1280, 70.0)
    code, body, _ = api.handle("POST", "/api/distance", {"iris_px": [f * 11.7 / 700] * 9, "image_w": 1280})
    assert code == 200 and abs(json.loads(body)["distance_mm"] - 700) < 1
    code, body, _ = api.handle("POST", "/api/distance", {"iris_px": [20.0] * 9, "image_w": 1280, "calibrate_mm": 500})
    assert json.loads(body)["f_px"] > 0
    srv.server_close()


def test_station_config_served_and_distance_and_scale_used(tmp_path: Path):
    from tools.va_server import VAApi
    st = tmp_path / "station.json"
    api = VAApi(tmp_path, station_file=st)
    assert json.loads(api.handle("GET", "/api/station")[1]) == {}
    st.write_text(json.dumps({"distance_mm": 4000, "px_per_mm": 3.6}))
    assert json.loads(api.handle("GET", "/api/station")[1])["distance_mm"] == 4000


def test_hfov_error_budget_matches_adr47():
    """خطأ زاوية الكاميرا الافتراضية (70°) يتحول إلى خطأ مسافة بنسبة حدودها 5–8% للانحراف المعقول (ADR-47)."""
    true_f = W.focal_px(1280, 66.0)
    ipx = true_f * W.IRIS_MM / 400.0
    est = W.estimate([ipx] * 9, 1280, 70.0)["distance_mm"]
    assert abs(est - 400.0) / 400.0 < 0.08
