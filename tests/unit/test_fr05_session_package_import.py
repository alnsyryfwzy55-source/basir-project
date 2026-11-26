"""FR-05: استيراد حزمة الجلسة 1.1 (مدخل غير موثوق)."""
import io
import json
import zipfile

import pytest

from core.io.session_package import PackageError, read_package


def make(manifest, files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        if manifest is not None:
            z.writestr("session.json", json.dumps(manifest))
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


def good():
    return {"schema_version": "1.1", "protocol": "primary_gaze", "device": {"model": "SM-G975F", "serial": "SECRET"},
            "shots": [{"step": "primary_gaze", "file": "shots/primary_gaze_1.jpg", "source": "camera", "tier": "A"}]}


def test_reads_valid_package_and_drops_unknown_fields():
    r = read_package(make(good(), {"shots/primary_gaze_1.jpg": b"jpegbytes"}))
    assert r["shots"][0].source == "camera" and r["shots"][0].data == b"jpegbytes"
    assert r["manifest"]["device_model"] == "SM-G975F" and "SECRET" not in json.dumps(r["manifest"])


@pytest.mark.parametrize("mut", [lambda m: m.update(schema_version="9.9"), lambda m: m.update(shots=[]),
                                 lambda m: m["shots"][0].update(file="../etc/passwd"), lambda m: m["shots"][0].update(file="/abs/x.jpg"),
                                 lambda m: m["shots"][0].update(file="shots/x.exe"), lambda m: m["shots"][0].update(file="shots\\x.jpg")])
def test_rejects_bad_manifest(mut):
    m = good()
    mut(m)
    with pytest.raises(PackageError):
        read_package(make(m, {"shots/primary_gaze_1.jpg": b"x"}))


def test_rejects_missing_file_not_zip_and_no_manifest():
    with pytest.raises(PackageError):
        read_package(make(good(), {}))
    with pytest.raises(PackageError):
        read_package(b"nope")
    with pytest.raises(PackageError):
        read_package(make(None, {"a.jpg": b"x"}))


def test_unknown_source_is_treated_as_weakest():
    m = good()
    m["shots"][0]["source"] = "satellite"
    assert read_package(make(m, {"shots/primary_gaze_1.jpg": b"x"}))["shots"][0].source == "gallery"


def test_fr05_real_capture_app_manifest_shape_is_accepted():
    """الشكل الفعلي الذي يكتبه تطبيق التصوير: file اسم نسبي، وdevice نص؛ والملفات تحت shots/ في الـ zip (ADR-41)."""
    import io, json, zipfile
    man = {"schema_version": "1.1", "protocol": "primary_gaze", "device": "SM-G975F", "finalized": True,
           "shots": [{"step": "primary_gaze", "slot": i, "file": f"primary_gaze_{i + 1}.jpg", "source": "camera", "tier": "A"} for i in range(3)], "rejected": []}
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("session.json", json.dumps(man))
        for i in range(3):
            z.writestr(f"shots/primary_gaze_{i + 1}.jpg", b"x")
    r = read_package(b.getvalue())
    assert len(r["shots"]) == 3 and r["manifest"]["device_model"] == "SM-G975F"


def test_fr05_bare_name_does_not_open_traversal():
    import io, json, zipfile
    for bad in ("../x.jpg", "a/../x.jpg", "x.exe"):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("session.json", json.dumps({"schema_version": "1.1", "shots": [{"file": bad}]}))
            z.writestr("shots/x.jpg", b"x")
        with pytest.raises(PackageError):
            read_package(b.getvalue())


def test_fr05_crop_applies_exact_pixels_without_resampling():
    """التطبيق يحدد قص حزمة العينين كنسب من الأصل؛ المستورد يقصّ البكسلات نفسها (PNG بلا فقد، قاعدة 11)."""
    import cv2
    import numpy as np
    from core.io.session_package import crop_image_bytes, _crop_of
    rng = np.random.default_rng(1)
    img = rng.integers(0, 255, (300, 400, 3), dtype=np.uint8)
    ok, jpg = cv2.imencode(".png", img)                                     # PNG كي تُقارن البكسلات حرفياً
    out = cv2.imdecode(np.frombuffer(crop_image_bytes(jpg.tobytes(), (0.25, 0.2, 0.75, 0.6)), np.uint8), cv2.IMREAD_COLOR)
    assert out.shape[:2] == (120, 200) and (out == img[60:180, 100:300]).all()
    assert _crop_of([0.1, 0.1, 0.9, 0.5]) == (0.1, 0.1, 0.9, 0.5)
    for bad in (None, [0, 0, 1], [0.5, 0, 0.2, 1], [0, 0, 1.2, 1], [0, 0, 0.02, 1], ["a", 0, 1, 1], [True, 0, 1, 1]):
        assert _crop_of(bad) is None
    assert crop_image_bytes(b"not an image", (0, 0, 1, 1)) is None


def test_fr05_crop_field_is_read_from_manifest():
    import io, json, zipfile
    man = {"schema_version": "1.1", "shots": [{"file": "a.jpg", "crop": [0.1, 0.2, 0.8, 0.6]}, {"file": "b.jpg", "crop": [0.9, 0.2, 0.1, 0.6]}]}
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("session.json", json.dumps(man)); z.writestr("shots/a.jpg", b"x"); z.writestr("shots/b.jpg", b"x")
    r = read_package(b.getvalue())
    assert r["shots"][0].crop == (0.1, 0.2, 0.8, 0.6) and r["shots"][1].crop is None
