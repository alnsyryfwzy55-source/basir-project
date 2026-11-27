"""واجهات منصة «بصير» (ADR-34): مرضى، جلسات، التقاط وفحص كل صورة، تحليل بإجماع الصور، مراجعة الفاحص، استيراد حزمة، تدقيق.

طبقة تنسيق فقط: القياس والفحص والقرار كلها في core/ (قاعدة 12، ADR-03). المخرج ليس تشخيصاً (نموذج بحثي، العتبات DRAFT).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import queue
import re
import secrets
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import cv2

import yaml

from core.calibration import screen_size
from core.decision import screen_rules
from core.decision import exam_density
from core.decision.shots_consensus import consensus_items
from core.io.session_package import PackageError, crop_image_bytes, read_package
from core.quality import provenance, shot_quality as sq
from core.report.plain_text import amsler_summary, color_summary, overall_for, photo_summary
from core.modules.anterior import load_cfg as anterior_cfg
from core.report.evidence import annotate as annotate_evidence
from core.report.visuals import build_visuals
from core.screen_tests import color_plates
from tools.app.store import AGE_BANDS, Store

ROOT = Path(__file__).resolve().parents[2]
EXAM_FILE = ROOT / "capture_app" / "app" / "src" / "main" / "assets" / "exams" / "primary_gaze.json"
MAX_SHOT = 40 * 1024 ** 2
MAX_PACKAGE = 600 * 1024 ** 2
DISCLAIMER = "أداة مساعدة تدعم الفحص الأولي، ولا تغني عن الفحص السريري."
SOURCES = ("camera", "camera_native", "gallery")
ID_INT = r"(\d{1,9})"


def _git_sha() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=3).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


class _Pool:
    """مجمّع نسخ المقسِّم: نسخة لكل خيط عامل (cv2.dnn غير آمنة للتوازي)، تُنشأ عند الحاجة حتى الحد."""

    def __init__(self, factory, size: int):
        self.factory, self.size, self.created = factory, max(1, size), 0
        self.q: queue.Queue = queue.Queue()
        self.lock = threading.Lock()

    @contextmanager
    def acquire(self):
        try:
            s = self.q.get_nowait()
        except queue.Empty:
            with self.lock:
                make = self.created < self.size
                self.created += make
            s = self.factory() if make else self.q.get()
        try:
            yield s
        finally:
            self.q.put(s)


def is_eligible(shot: dict) -> bool:
    """تدخل القرار: مقبولة بدقة A أو B (ADR-50: كل فحص له أدنى دقة في exam_density_v1)، والمعرض بشرط إثبات الأصل (ADR-48)."""
    prov = ((shot.get("metrics") or {}).get("capture") or {}).get("provenance") or {}
    return bool(shot["accepted"] and not shot["deleted"] and shot["tier"] in ("A", "B") and (shot["source"] != "gallery" or prov.get("verified")))


class PlatformApi:
    def __init__(self, data: Path, weights: Path, segmenter=None, analyzer=None, pin: str | None = None, prefetch: bool | None = None):
        self.data = Path(data)
        self.store = Store(self.data / "platform")
        self.weights = Path(weights)
        self.cfg = sq.load_cfg()
        self.dens = exam_density.load_cfg()
        self.prov_cfg = yaml.safe_load((ROOT / "configs" / "provenance_v1.yaml").read_text(encoding="utf-8"))
        cpu = int(os.environ.get("BASIR_MAX_WORKERS") or 0) or os.cpu_count() or 2      # على الهاتف يحدّه التطبيق (ADR-39)
        injected = segmenter is not None
        self._factory = (lambda: segmenter) if injected else self._load_seg
        self.upload_pool = _Pool(self._factory, 1 if injected else max(1, min(2, cpu // 2)))      # فحص الصور المرفوعة
        self.live_pool = _Pool(self._factory, 1)                                                  # المعاينة الحية منفصلة فلا تؤخر الرفع
        self.workers = 1 if injected else max(1, min(4, cpu))
        self.analysis_pool = _Pool(self._factory, self.workers)
        self.analyzer = analyzer or self._analyze_real
        self.prefetch = (analyzer is None) if prefetch is None else prefetch          # تحليل كل صورة مقبولة في الخلفية أثناء تصوير التالية
        self._pre: dict = {}
        self._color: dict = {}                                                       # اختبارات الألوان الجارية (الأرقام الصحيحة على الخادم فقط)
        self._color_exec = ThreadPoolExecutor(max_workers=3)
        self._color_lock = threading.Lock()
        self._pre_exec = ThreadPoolExecutor(max_workers=max(1, self.workers - 1)) if self.prefetch else None
        self.pin = pin
        self._secret = secrets.token_bytes(32)
        self._fails = 0
        self._versions: dict | None = None
        self.exam = json.loads(EXAM_FILE.read_text(encoding="utf-8")) if EXAM_FILE.exists() else {"id": "primary_gaze", "title_ar": "فحص الجفن والحول", "steps": []}

    # ---- مشتركات
    def _load_seg(self):
        from core.perception.onnx_segmenter import load_segmenter
        return load_segmenter(self.weights)

    def evidence_levels(self) -> dict:
        """مستوى الدليل لكل فحص للواجهة (يُعرض كشارة قصيرة؛ الأساس والمصدر في التوثيق)."""
        from core.report.evidence import load_cfg as ev
        c = ev()
        return {k: {"level": m["level"], "label_ar": c["levels"][m["level"]]["label_ar"]} for k, m in c["modules"].items()}

    def guide(self) -> dict:
        """عتبات إرشاد التصوير الحي وقص العينين للمتصفح (configs/capture_guidance_v1.yaml) مع حدود الإضاءة والدقة من إعداد القبول."""
        g = yaml.safe_load((ROOT / "configs" / "capture_guidance_v1.yaml").read_text(encoding="utf-8"))
        g.update(luma_min=self.cfg["exposure"]["luma_min"], luma_max=self.cfg["exposure"]["luma_max"], min_px_per_mm_a=self.cfg["resolution"]["min_px_per_mm_a"])
        return g

    def versions(self) -> dict:
        if self._versions is None:
            h = hashlib.sha256(self.weights.read_bytes()).hexdigest()[:12] if self.weights.exists() else "missing"
            self._versions = {"code": _git_sha(), "model_sha256": h, "quality": self.cfg["version"], "decision": "decision_v1", "protocol": "primary_gaze_v1"}
        return self._versions

    @staticmethod
    def _measures(doc: dict, shot: dict) -> dict:
        p, tr, an = doc.get("ptosis_decision") or {}, doc.get("tropia_experimental") or {}, doc.get("anisocoria_experimental") or {}
        return {"shot_id": shot["id"], "px_per_mm": shot["metrics"].get("px_per_mm"), "sharpness": shot["metrics"].get("sharpness"),
                "mrd1": p.get("mrd1_mm"), "mrd1_u": p.get("mrd1_u_mm"), "asym": p.get("asymmetry_mm"),
                "h_pd": tr.get("horizontal_pd"), "h_u": tr.get("h_u_pd"), "v_pd": tr.get("vertical_pd"), "v_u": tr.get("v_u_pd"),
                "pupil_od": an.get("median_od_mm"), "pupil_os": an.get("median_os_mm"),
                "redness": (doc.get("redness_decision") or {}).get("index"), "cover": (doc.get("lidheight_decision") or {}).get("cover_mm"),
                "fissure": {k: ((doc.get("eyes", {}).get(n) or {}).get("lids") or {}).get("fissure_mm") for k, n in (("OD", "image_left_eye"), ("OS", "image_right_eye"))}}

    def thresholds(self) -> dict:
        try:
            c = yaml.safe_load((ROOT / "configs" / "decision_v1.yaml").read_text(encoding="utf-8"))
            return {"mrd1_refer_mm": c["ptosis"]["mrd1_refer_mm"], "asymmetry_refer_mm": c["ptosis"]["asymmetry_refer_mm"], "tropia_refer_pd": c["tropia"]["refer_pd"],
                    "min_px_per_mm": self.cfg["resolution"]["min_px_per_mm_a"], "min_sharpness": self.cfg["sharpness"]["min"],
                    "redness_unsure": anterior_cfg()["redness"]["unsure_index"], "redness_refer": anterior_cfg()["redness"]["refer_index"]}
        except Exception:
            return {}

    def selfcheck(self) -> dict:
        """فحص ذاتي سريع: النموذج يُحمَّل ويعالج صورة اصطناعية، وقاعدة البيانات تعمل."""
        checks = []
        t0, ok, detail = time.time(), False, ""
        try:
            import numpy as np
            with self.upload_pool.acquire() as seg:
                seg.labels(np.full((256, 256, 3), 127, np.uint8))
            ok, detail = True, f"{time.time() - t0:.1f} ث"
        except Exception as e:
            detail = f"{type(e).__name__}"
        checks.append({"name": "النموذج", "ok": ok, "detail": detail})
        try:
            self.store.stats()
            checks.append({"name": "قاعدة البيانات", "ok": True, "detail": ""})
        except Exception as e:
            checks.append({"name": "قاعدة البيانات", "ok": False, "detail": type(e).__name__})
        v = self.data / "vendor" / "mediapipe"
        checks.append({"name": "اختبار قصر النظر", "ok": (v / "vision_bundle.mjs").is_file(), "detail": ""})
        return {"ok": all(c["ok"] for c in checks[:3]), "checks": checks}

    def _analyze_real(self, photo: Path, out: Path) -> dict:
        from bench.run_photo import run as run_photo
        try:
            with self.analysis_pool.acquire() as seg:
                return run_photo(photo, self.weights, None, out, seg)
        except SystemExit as e:
            raise ValueError(f"unreadable image: {e}")

    # ---- المصادقة
    def token(self) -> str:
        return hmac.new(self._secret, b"basir-auth", hashlib.sha256).hexdigest()

    def authed(self, headers) -> bool:
        if not self.pin:
            return True
        m = re.search(r"basir_auth=([0-9a-f]{64})", headers.get("Cookie", "") or "")
        return bool(m) and hmac.compare_digest(m.group(1), self.token())

    # ---- المسارات
    def handle(self, method: str, raw_path: str, headers, body: bytes, client_ip: str = "") -> tuple[int, bytes, str, dict] | None:
        u = urlparse(raw_path)
        p, q = u.path, {k: v[0] for k, v in parse_qs(u.query).items()}
        if not p.startswith("/api/p/"):
            return None
        try:
            return self._route(method, p[len("/api/p"):], q, headers, body, client_ip)
        except ValueError as e:
            return self._j({"error": str(e)}, 400)
        except Exception:
            traceback.print_exc(file=sys.stderr)                                    # التفاصيل في سجل الخادم فقط
            return self._j({"error": "internal", "message": "حدث خطأ غير متوقع. أعد المحاولة."}, 500)

    @staticmethod
    def _j(obj, code=200, extra=None):
        return code, json.dumps(obj, ensure_ascii=False, default=float).encode(), "application/json", extra or {}

    def _body_json(self, body: bytes) -> dict:
        try:
            d = json.loads(body or b"{}")
        except ValueError:
            raise ValueError("invalid JSON")
        if not isinstance(d, dict):
            raise ValueError("invalid JSON")
        return d

    def _route(self, method, p, q, headers, body, client_ip=""):
        if p == "/state" and method == "GET":
            return self._j({"app": "basir", "auth_required": bool(self.pin), "authed": self.authed(headers), "weights_ok": self.weights.exists()})
        if p == "/diag" and method == "GET":                                      # تقرير أعطال للدعم: إصدارات المكتبات وآخر ما كُتب في سجل الأخطاء
            if self.pin and not self.authed(headers):
                return self._j({"error": "unauthorized"}, 401)
            out: dict = {"libs": {}, "log": "", "crash": ""}
            for mod in ("numpy", "scipy", "cv2", "yaml"):
                try:
                    out["libs"][mod] = str(__import__(mod).__version__)
                except Exception as e:
                    out["libs"][mod] = f"unavailable: {type(e).__name__}"
            for key, name in (("log", "diag.log"), ("crash", "crash.log")):
                f = self.data / name
                if f.is_file():
                    out[key] = f.read_text(encoding="utf-8", errors="replace")[-6000:]
            return self._j(out)
        if p == "/login" and method == "POST":
            pin = str(self._body_json(body).get("pin", ""))
            if self.pin and hmac.compare_digest(pin.encode(), self.pin.encode()):
                self._fails = 0
                return self._j({"ok": True}, 200, {"Set-Cookie": f"basir_auth={self.token()}; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800"})
            self._fails += 1
            time.sleep(min(0.3 * self._fails, 3))
            return self._j({"error": "رمز الدخول غير صحيح"}, 401)
        if not self.authed(headers):
            return self._j({"error": "auth_required"}, 401)
        S = self.store
        if p == "/config" and method == "GET":
            c = self.cfg
            return self._j({"age_bands": AGE_BANDS, "exam": self.exam, "required_shots": c["consensus"]["required_shots"], "max_shots": c["consensus"]["max_shots"],
                            "min_valid_shots": c["consensus"]["min_valid_shots"], "min_px_per_mm_a": c["resolution"]["min_px_per_mm_a"], "reasons_ar": sq.REASONS_AR,
                            "live_frame_width": c["live"]["frame_width_px"], "guide": self.guide(), "evidence": self.evidence_levels(), "versions": self.versions(), "disclaimer": DISCLAIMER, "quality_status": c["status"]})
        if p == "/stats" and method == "GET":
            return self._j(S.stats())
        if p == "/patients":
            if method == "GET":
                return self._j(S.list_patients())
            d = self._body_json(body)
            if d.get("consent") is not True:
                raise ValueError("الموافقة على الفحص مطلوبة")
            return self._j(S.create_patient(str(d.get("age_band", "")), bool(d.get("wears_correction")), str(d.get("notes", ""))), 201)
        if p == "/sessions":
            if method == "GET":
                return self._j(S.list_sessions(int(q.get("limit", 100)), q.get("patient_id")))
            d = self._body_json(body)
            return self._j(S.create_session(str(d.get("patient_id", "")), "web", str(d.get("device", ""))), 201)
        if p == "/health" and method == "GET":
            if getattr(self, "_health", None) is None:
                self._health = self.selfcheck()
            return self._j(self._health)
        if p == "/screen-tests/config" and method == "GET":
            f = ROOT / "configs" / "screen_tests_v1.yaml"
            return self._j(yaml.safe_load(f.read_text(encoding="utf-8")))
        if p == "/screen-size" and method == "GET":
            return self._screen_size(q, client_ip)
        if p == "/screen-tests/status" and method == "GET":
            v = self.data / "vendor" / "mediapipe"
            ok = all((v / f).is_file() for f in ("vision_bundle.mjs", "face_landmarker.task", "wasm/vision_wasm_internal.wasm"))
            return self._j({"farpoint_ready": ok, "station": (self.data / "station.json").is_file()})
        if p == "/screen-tests":
            if method == "GET":
                return self._j(S.list_screen_tests(q.get("patient_id"), int(q.get("limit", 100))))
            d = self._body_json(body)
            sm = d.get("summary")
            if d.get("kind") not in ("va", "farpoint", "amsler", "color") or not isinstance(sm, dict) or (sm.get("overall") or {}).get("level") not in ("ok", "refer", "unsure"):
                raise ValueError("bad test result")
            if len(json.dumps(d, default=str)) > 60000:
                raise ValueError("result too large")
            return self._j(S.add_screen_test(str(d.get("patient_id", "")), d["kind"], sm, d.get("detail") if isinstance(d.get("detail"), dict) else {}), 201)
        if p.startswith("/color/"):
            return self._color_route(method, p[len("/color"):], body)
        if p == "/amsler/evaluate" and method == "POST":
            return self._amsler(body)
        if p == "/live" and method == "POST":
            return self._live(q, body)
        if p == "/import" and method == "POST":
            return self._import(q, body)
        m = re.match(r"^/sessions/(S-[0-9a-f]{16})(/.*)?$", p)
        if m:
            return self._session_route(method, m.group(1), m.group(2) or "", q, body)
        return self._j({"error": "not found"}, 404)

    # ---- جلسة واحدة
    def _session_route(self, method, sid, sub, q, body):
        S = self.store
        sess = S.get_session(sid)
        if not sess:
            return self._j({"error": "الجلسة غير موجودة"}, 404)
        if sub == "" and method == "GET":
            for s_ in sess["shots"]:
                s_["eligible"] = is_eligible(s_)
            sess["eligible_count"] = sum(is_eligible(s) for s in sess["shots"])
            sess["patient"] = S.get_patient(sess["patient_id"])
            return self._j(sess)
        if sub == "/delete" and method == "POST":
            S.delete_session(sid)
            return self._j({"ok": True})
        if sub == "/shot" and method == "POST":
            if sess["status"] != "capturing":
                return self._j({"error": "الجلسة أُغلقت، ابدأ جلسة جديدة"}, 409)
            return self._ingest_http(sid, q, body)
        m = re.match(r"^/shots/" + ID_INT + r"/delete$", sub)
        if m and method == "POST":
            sh = S.get_shot(int(m.group(1)))
            if not sh or sh["session_id"] != sid:
                return self._j({"error": "not found"}, 404)
            if sess["status"] != "capturing":
                return self._j({"error": "الجلسة أُغلقت"}, 409)
            S.mark_shot_deleted(sh["id"])
            self._pre.pop(sh["id"], None)
            S.audit(sid, "examiner", "shot_deleted", {"shot": sh["id"]})
            return self._j({"ok": True})
        if sub == "/finalize" and method == "POST":
            if sess["status"] not in ("capturing", "error"):
                return self._j({"error": "الجلسة أُغلقت مسبقاً"}, 409)
            if not any(is_eligible(s) for s in sess["shots"]) and not sess["shots"]:
                return self._j({"error": "لا توجد صور بعد"}, 409)
            S.set_status(sid, "analyzing")
            S.audit(sid, "platform", "finalize_started", {"eligible": sum(is_eligible(s) for s in sess["shots"])})
            threading.Thread(target=self._analyze_session, args=(sid,), daemon=True).start()
            return self._j(S.get_session(sid))
        if sub == "/review" and method == "POST":
            if sess["status"] != "done":
                return self._j({"error": "لا مراجعة قبل اكتمال التحليل"}, 409)
            d = self._body_json(body)
            if d.get("verdict") not in ("agree", "disagree"):
                raise ValueError("verdict must be agree or disagree")
            final = d.get("final") if d.get("final") in ("ok", "refer", "unsure") else None
            rev = {"verdict": d["verdict"], "final": final, "note": str(d.get("note", ""))[:1000], "examiner": str(d.get("examiner", ""))[:60], "at": time.time()}
            S.set_review(sid, rev)
            S.audit(sid, rev["examiner"] or "examiner", "review_added", {"verdict": rev["verdict"], "final": final})
            return self._j(rev)
        if sub == "/audit" and method == "GET":
            return self._j(S.audit_entries(sid))
        m = re.match(r"^/file/(shot|thumb|overlay|seg|conf|red|crop_od|crop_os)/" + ID_INT + r"$", sub)
        if m and method == "GET":
            return self._file(sid, m.group(1), int(m.group(2)))
        return self._j({"error": "not found"}, 404)

    # ---- الصور والفحص
    def _ingest_http(self, sid, q, body):
        source = q.get("source", "camera")
        if source not in SOURCES:
            raise ValueError("bad source")
        if not body or len(body) > MAX_SHOT:
            raise ValueError("bad image size")
        meta = {}
        if q.get("meta"):
            try:
                m = json.loads(q["meta"])
                meta = m if isinstance(m, dict) else {}
            except ValueError:
                meta = {}
        camera = "front" if q.get("camera") == "front" else "back"
        return self._j(self._ingest(sid, q.get("step", "primary_gaze")[:40], body, source, {**meta, "facing": camera}), 200)

    def _ingest(self, sid: str, step: str, data: bytes, source: str, meta: dict) -> dict:
        S = self.store
        sess_dir = S.session_dir(sid)
        step_cfg = next((s for s in self.exam.get("steps", []) if s["id"] == step), None)
        require_glint = bool(step_cfg.get("require_glint")) if step_cfg else None
        if meta.get("facing") == "front":                                           # الكاميرا الأمامية بلا فلاش: لا شرط لمعة
            require_glint = False
        img = sq.decode(data)
        if source == "gallery" and img is not None:                                   # صورة المعرض تدخل القرار إن أثبتت خصائصها (ADR-48)
            # الواجهة تقصّ الصورة وتعيد ترميزها فيضيع EXIF: تمرّر حقول الصورة الأصلية وبُعديها قبل القص (قابلة للتزوير كـEXIF نفسه، فالمستوى تقديري)
            cl = meta.get("crop") if isinstance(meta.get("crop"), dict) else {}
            ex, src = cl.get("exif"), cl.get("src")
            if isinstance(ex, dict) and isinstance(src, list) and len(src) == 2 and all(isinstance(v, (int, float)) for v in src):
                prov = provenance.evaluate({k: ex.get(k) for k in ("make", "model", "software", "exposure_time", "iso", "datetime_original", "flash", "px_x", "px_y")}, int(src[0]), int(src[1]), self.prov_cfg)
            else:
                prov = provenance.check(data, img.shape[1], img.shape[0], self.prov_cfg)
            meta = {**meta, "provenance": prov}
        with self.upload_pool.acquire() as seg:
            verdict = sq.check_shot(img, seg, self.cfg, require_glint)
        ext = ".png" if data[:4] == b"\x89PNG" else ".jpg"
        n = len(S.list_shots(sid, include_deleted=True)) + 1
        folder = "shots" if verdict.accepted else "rejected"
        rel = f"{folder}/{step}_{n}{ext}"
        if img is not None or verdict.accepted:
            (sess_dir / folder).mkdir(exist_ok=True)
            (sess_dir / rel).write_bytes(data)                                      # الأصل كما وصل (قاعدة 10)
        else:
            rel = ""
        shot = S.add_shot(sid, step, rel, source, verdict.tier, verdict.accepted, verdict.reasons, {**verdict.metrics, "capture": meta})
        if self.prefetch and is_eligible(shot) and self._pre_exec is not None:
            self._pre[shot["id"]] = self._pre_exec.submit(self.analyzer, sess_dir / rel, sess_dir / "analysis" / str(shot["id"]))
        S.audit(sid, "platform", "shot_accepted" if verdict.accepted else "shot_rejected", {"shot": shot["id"], "reasons": verdict.reasons, "tier": verdict.tier, "source": source})
        shots = S.list_shots(sid)
        return {"accepted": verdict.accepted, "tier": verdict.tier, "reasons": verdict.reasons, "reasons_ar": [sq.REASONS_AR.get(r, r) for r in verdict.reasons],
                "eligible": is_eligible(shot), "shot": self._slim(shot),
                "counts": {"accepted": sum(s["accepted"] for s in shots), "eligible": sum(is_eligible(s) for s in shots), "required": self.cfg["consensus"]["required_shots"]}}

    @staticmethod
    def _slim(s: dict) -> dict:
        m = s["metrics"]
        return {"id": s["id"], "step": s["step"], "source": s["source"], "tier": s["tier"], "accepted": s["accepted"], "reasons": s["reasons"],
                "px_per_mm": m.get("px_per_mm"), "sharpness": m.get("sharpness"), "size": m.get("size")}

    def _screen_size(self, q, client_ip):
        """حجم شاشة المتصفح للمعايرة بلا بطاقة. الخادم لا يقرأ EDID إلا لطلب من الحاسوب نفسه (شاشته هي شاشة المتصفح)."""
        try:
            w, h = int(q["w"]), int(q["h"])
        except (KeyError, ValueError):
            raise ValueError("w and h required")
        if q.get("diag"):
            try:
                return self._j({"ok": True, "source": "diagonal", "px_per_mm": screen_size.px_per_mm_from_diagonal(float(q["diag"]), w, h), "diag_in": float(q["diag"])})
            except ValueError as e:
                return self._j({"ok": False, "reason": str(e)})
        if client_ip not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return self._j({"ok": False, "reason": "remote_client"})
        e = screen_size.pick(screen_size.read_edids(), w, h)
        if e is None:
            return self._j({"ok": False, "reason": "no_edid_match"})
        return self._j({"ok": True, "source": e["source"], "px_per_mm": e["px_per_mm"], "diag_in": e["diag_in"], "width_mm": e["width_mm"]})

    # ---- اختبار رؤية الألوان: لوحات مولَّدة على الخادم، والإجابات الصحيحة لا تغادره حتى النهاية
    def _color_route(self, method, sub, body):
        S = self.store
        if sub == "/start" and method == "POST":
            d = self._body_json(body)
            pid = str(d.get("patient_id") or "")
            if pid and not S.get_patient(pid):
                raise ValueError("unknown patient")
            plan = color_plates.plan_test(secrets.randbelow(2**31 - 2) + 1)
            tid = secrets.token_hex(8)
            with self._color_lock:
                if len(self._color) >= 100:
                    self._color.pop(next(iter(self._color)))
                self._color[tid] = {"plan": plan, "answers": {}, "patient_id": pid, "futures": {}, "result": None}
            for i in range(len(plan)):
                self._plate_future(tid, i)
            return self._j({"id": tid, "n": len(plan)}, 201)
        m = re.match(r"^/([0-9a-f]{16})/(plate/(\d{1,2})|answer|finish)$", sub)
        if not m:
            return self._j({"error": "not found"}, 404)
        t = self._color.get(m.group(1))
        if t is None:
            return self._j({"error": "الاختبار غير موجود أو انتهى"}, 404)
        n = len(t["plan"])
        if m.group(2).startswith("plate") and method == "GET":
            i = int(m.group(3))
            if not 0 <= i < n:
                return self._j({"error": "not found"}, 404)
            img = self._plate_future(m.group(1), i).result(timeout=60)
            return 200, img, "image/png", {"Cache-Control": "no-store"}
        if m.group(2) == "answer" and method == "POST":
            d = self._body_json(body)
            i, a = d.get("i"), str(d.get("answer", "")).strip()
            if not isinstance(i, int) or not 0 <= i < n or not re.fullmatch(r"\d{1,2}|none", a):
                raise ValueError("bad answer")
            if t["result"] is None:
                t["answers"][i] = a
            return self._j({"ok": True, "answered": len(t["answers"]), "n": n})
        if m.group(2) == "finish" and method == "POST":
            if t["result"] is None:
                res = screen_rules.decide_color(t["plan"], t["answers"])
                summ = color_summary(res)
                plates = [{"kind": p["kind"], "number": p["number"], "answer": t["answers"].get(i), "ok": str(t["answers"].get(i, "")) == p["number"]} for i, p in enumerate(t["plan"])]
                if t["patient_id"]:
                    S.add_screen_test(t["patient_id"], "color", summ, {"correct": res["correct"], "n_rg": res["n_rg"], "control_ok": res["control_ok"], "plates": plates})
                t["result"] = {"summary": summ, "correct": res["correct"], "n_rg": res["n_rg"], "plates": plates}
            return self._j(t["result"])
        return self._j({"error": "not found"}, 404)

    def _plate_future(self, tid: str, i: int):
        t = self._color[tid]
        with self._color_lock:
            if i not in t["futures"]:
                p = t["plan"][i]

                def make():
                    img, _meta = color_plates.make_plate(p["number"], p["kind"], p["seed"], 720)
                    ok, png = cv2.imencode(".png", img)
                    return png.tobytes()
                t["futures"][i] = self._color_exec.submit(make)
            return t["futures"][i]

    # ---- شبكة أمسلر: العلامات من العميل، والقرار والملخص من النواة
    def _amsler(self, body):
        d = self._body_json(body)
        n = d.get("n")
        if not isinstance(n, int) or not 8 <= n <= 40:
            raise ValueError("bad grid size")
        eyes = {}
        for k in ("OD", "OS"):
            e = (d.get("eyes") or {}).get(k)
            if not isinstance(e, dict):
                continue
            marks = e.get("marks") or []
            if not isinstance(marks, list) or len(marks) > n * n or any(not (isinstance(m, list) and len(m) == 2 and all(isinstance(v, int) and 0 <= v < n for v in m)) for m in marks):
                raise ValueError("bad marks")
            a = e.get("answers") or {}
            eyes[k] = {"marks": marks, "answers": {key: bool(a.get(key)) for key in screen_rules.ANSWER_KEYS}}
        res = screen_rules.decide_amsler(eyes, n)
        summ = amsler_summary(res)
        pid = str(d.get("patient_id") or "")
        if pid:
            self.store.add_screen_test(pid, "amsler", summ, {"eyes": {k: {"marks": len(v["marks"]), "answers": [a for a, y in v["answers"].items() if y]} for k, v in eyes.items()}, "grid_n": n})
        return self._j({"summary": summ, "decision": res["decision"]})

    def _live(self, q, body):
        if not body or len(body) > 3 * 1024 ** 2:
            raise ValueError("bad frame")
        img = sq.decode(body)
        if img is None:
            raise ValueError("bad frame")
        full = float(q.get("full_width", img.shape[1]))
        with self.live_pool.acquire() as seg:
            out = sq.live_check(img, seg, min(max(full, 320.0), 12000.0), self.cfg, require_glint=q.get("camera") != "front")
        out["hints_ar"] = [sq.REASONS_AR.get(h, h) for h in out["hints"]]
        return self._j(out)

    def _import(self, q, body):
        pid = q.get("patient_id", "")
        if not self.store.get_patient(pid):
            raise ValueError("اختر مريضاً صالحاً")
        if not body or len(body) > MAX_PACKAGE:
            raise ValueError("bad package size")
        try:
            pkg = read_package(body)
        except PackageError as e:
            raise ValueError(f"حزمة غير صالحة: {e}")
        man = pkg["manifest"]
        sess = self.store.create_session(pid, "package", man["device_model"])
        sid = sess["id"]
        self.store.audit(sid, "platform", "package_imported", {"schema": man["schema_version"], "shots": len(pkg["shots"]), "app_rejected": man["app_rejected"]})
        results = []
        for s in pkg["shots"]:
            data, meta = s.data, {"imported": True, "claimed_tier": s.claimed_tier}
            if s.crop:                                                              # الأصل لإطار كامل: نحلّل حزمة العينين التي حدّدها المستخدم، ونحفظ الأصل للتدقيق (ADR-41)
                cropped = crop_image_bytes(s.data, s.crop)
                if cropped:
                    od = self.store.session_dir(sid) / "originals"
                    od.mkdir(exist_ok=True)
                    (od / Path(s.name).name).write_bytes(s.data)
                    data, meta = cropped, {**meta, "crop": list(s.crop), "original": Path(s.name).name}
            results.append(self._ingest(sid, s.step, data, s.source, meta))
        return self._j({"session_id": sid, "results": [{"accepted": r["accepted"], "reasons": r["reasons"], "eligible": r["eligible"]} for r in results]}, 201)

    # ---- الملفات
    def _file(self, sid, kind, shot_id):
        S = self.store
        sh = S.get_shot(shot_id)
        if not sh or sh["session_id"] != sid or sh["deleted"] or not sh["file"]:
            return self._j({"error": "not found"}, 404)
        d = S.session_dir(sid)
        if kind == "shot":
            f = d / sh["file"]
        elif kind in ("overlay", "seg", "conf", "red", "crop_od", "crop_os"):
            f = d / "analysis" / str(shot_id) / ("overlay.jpg" if kind == "overlay" else f"{kind}.jpg")
        else:
            f = d / "thumbs" / f"{shot_id}.jpg"
            if not f.exists() and (d / sh["file"]).exists():
                img = cv2.imread(str(d / sh["file"]))
                if img is not None:
                    k = 640 / max(img.shape[:2])
                    f.parent.mkdir(exist_ok=True)
                    cv2.imwrite(str(f), cv2.resize(img, None, fx=min(k, 1.0), fy=min(k, 1.0), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not f.exists():
            return self._j({"error": "not found"}, 404)
        return 200, f.read_bytes(), "image/png" if f.suffix == ".png" else "image/jpeg", {"Cache-Control": "private, max-age=3600"}

    # ---- التحليل
    def _analyze_session(self, sid: str) -> None:
        S = self.store
        try:
            sess = S.get_session(sid)
            shots = sess["shots"]
            elig = [s for s in shots if is_eligible(s)][: self.cfg["consensus"]["max_shots"]]
            per_shot, excluded, notes, series, docs = [], [], [], [], {}
            for s in shots:
                if s["id"] not in [e["id"] for e in elig] and s["accepted"]:
                    excluded.append({"id": s["id"], "why": "المعرض: خصائص الصورة لا تثبت أنها لقطة كاميرا غير معدَّلة" if s["source"] == "gallery" else "دقة أقل من المطلوب للقياس" if s["tier"] != "A" else "زيادة عن الحد"})
            def one(s):
                try:
                    fut = self._pre.pop(s["id"], None)                              # نتيجة جاهزة من التحليل المسبق إن وُجدت
                    if fut is not None:
                        return s, fut.result(), None
                    return s, self.analyzer(S.session_dir(sid) / s["file"], S.session_dir(sid) / "analysis" / str(s["id"])), None
                except Exception as e:
                    return s, None, e

            with ThreadPoolExecutor(max_workers=self.workers) as ex:                 # الصور تُحلَّل بالتوازي (النتيجة بالترتيب نفسه)
                outcomes = list(ex.map(one, elig))
            for s, doc, err in outcomes:
                if err is not None:
                    excluded.append({"id": s["id"], "why": "تعذّر التحليل"})
                    S.audit(sid, "platform", "shot_analysis_failed", {"shot": s["id"], "error": f"{type(err).__name__}: {err}"[:200]})
                    continue
                summ = photo_summary(doc)
                summ["items"] = exam_density.filter_items(summ["items"], s["tier"], self.dens)      # دقة B لا تُحتسب لفحص الانحراف والحدقة (ADR-50)
                docs[str(s["id"])] = (s, doc)
                series.append(self._measures(doc, s))
                notes += summ["notes"]
                per_shot.append({"shot_id": str(s["id"]), "sharpness": float(s["metrics"].get("sharpness", 0)), "items": summ["items"], "notes": summ["notes"]})
            cons = consensus_items(per_shot, self.cfg["consensus"]["min_valid_shots"], self.cfg["consensus"]["refer_fraction"])
            cons["items"] = exam_density.complete_items(cons["items"], [(s["tier"], float((s["metrics"] or {}).get("px_per_mm") or 0)) for s in elig], self.dens, self.cfg["resolution"]["min_px_per_mm_a"]) if cons["items"] else cons["items"]
            if cons["items"]:
                cons["overall"] = overall_for(cons["items"])
            annotate_evidence(cons["items"], series)                                   # مستوى الدليل واتساق القياس بين الصور (ADR-44)
            reasons_count: dict[str, int] = {}
            for s in shots:
                for r in s["reasons"]:
                    reasons_count[r] = reasons_count.get(r, 0) + 1
            rep = cons.get("representative")
            visuals: dict = {}
            if rep and rep in docs:                                                  # صور توضيحية للصورة الممثلة (غير حرجة: أي فشل يُتجاهل)
                try:
                    s_rep, d_rep = docs[rep]
                    with self.analysis_pool.acquire() as seg:
                        visuals = build_visuals(S.session_dir(sid) / s_rep["file"], d_rep, seg, S.session_dir(sid) / "analysis" / rep)
                except Exception:
                    traceback.print_exc(file=sys.stderr)
            result = {"overall": cons["overall"], "items": cons["items"], "notes": list(dict.fromkeys(notes)), "n_valid": cons["n_valid"], "n_total": len(shots),
                      "excluded": excluded, "rejected_reasons": reasons_count, "representative_shot": int(rep) if rep else None, "visuals": visuals, "series": series, "thresholds": self.thresholds(), "versions": self.versions(),
                      "scale_note": "القيم الرقمية تقديرية وتُفسَّر بإشراف الفاحص.", "disclaimer": DISCLAIMER}
            S.set_status(sid, "done", result)
            S.audit(sid, "platform", "analysis_done", {"result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True, default=float).encode()).hexdigest(), "level": cons["overall"]["level"], "n_valid": cons["n_valid"]})
        except Exception as e:
            traceback.print_exc(file=sys.stderr)
            S.set_status(sid, "error", None, "تعذّر التحليل. أعد المحاولة.")
            S.audit(sid, "platform", "analysis_error", {"error": f"{type(e).__name__}: {e}"[:200]})
