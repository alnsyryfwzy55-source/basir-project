"""تخزين المنصة: SQLite + ملفات الصور + سجل تدقيق لكل جلسة (FR-05، FR-20، NFR-06).

لا أسماء ولا هويات: المريض رمز مستعار (P-0001) وفئة عمرية فقط. الصور الأصلية تُحفظ كما وصلت ولا تُعدَّل (قاعدة 10).
سجل التدقيق سلسلة بصمات (core/io/audit_log) يكشف العبث ولا يمنعه (حد معلن في docs/specification.md: حذف الذيل لا يُكشف).
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from core.io import audit_log
from core.io.package import new_session_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS patients(id TEXT PRIMARY KEY, created REAL, age_band TEXT, wears_correction INTEGER, consent_at REAL, notes TEXT);
CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, patient_id TEXT, created REAL, status TEXT, exam TEXT, source TEXT, device TEXT, result TEXT, error TEXT, review TEXT);
CREATE TABLE IF NOT EXISTS shots(id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, step TEXT, file TEXT, source TEXT, tier TEXT, accepted INTEGER, deleted INTEGER DEFAULT 0, reasons TEXT, metrics TEXT, t REAL);
CREATE TABLE IF NOT EXISTS screen_tests(id INTEGER PRIMARY KEY AUTOINCREMENT, patient_id TEXT, kind TEXT, created REAL, summary TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS ix_shots_s ON shots(session_id);
CREATE INDEX IF NOT EXISTS ix_sessions_p ON sessions(patient_id);
"""
AGE_BANDS = ["0-2", "3-5", "6-10", "11-17", "18-29", "30-49", "50-64", "65+"]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, root: Path):
        self.root = Path(root)
        (self.root / "sessions").mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.root / "platform.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.lock = threading.RLock()
        with self.lock:
            self.db.executescript(SCHEMA)
            self.db.commit()

    # ---- مساعدات
    def _q(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.db.execute(sql, args).fetchall()

    def _x(self, sql: str, args: tuple = ()) -> int:
        with self.lock:
            cur = self.db.execute(sql, args)
            self.db.commit()
            return cur.lastrowid

    def session_dir(self, sid: str) -> Path:
        return self.root / "sessions" / sid

    def audit(self, sid: str | None, actor: str, event: str, detail: dict | None = None) -> None:
        path = (self.session_dir(sid) / "audit.jsonl") if sid else (self.root / "audit.jsonl")
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.lock:
            audit_log.append(path, _now_iso(), actor, event, detail)

    def audit_entries(self, sid: str) -> dict:
        p = self.session_dir(sid) / "audit.jsonl"
        if not p.exists():
            return {"entries": [], "intact": True}
        entries = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        try:
            audit_log.verify(p)
            ok = True
        except audit_log.AuditError as e:
            ok = False
            return {"entries": entries, "intact": False, "error": str(e)}
        return {"entries": entries, "intact": ok}

    # ---- المرضى
    def create_patient(self, age_band: str, wears_correction: bool, notes: str = "") -> dict:
        if age_band not in AGE_BANDS:
            raise ValueError("bad age_band")
        with self.lock:
            n = self.db.execute("SELECT COUNT(*) FROM patients").fetchone()[0] + 1
            pid = f"P-{n:04d}"
            self.db.execute("INSERT INTO patients VALUES(?,?,?,?,?,?)", (pid, time.time(), age_band, int(bool(wears_correction)), time.time(), (notes or "")[:300]))
            self.db.commit()
        self.audit(None, "platform", "patient_created", {"patient": pid, "consent": True})
        return self.get_patient(pid)

    def get_patient(self, pid: str) -> dict | None:
        r = self._q("SELECT * FROM patients WHERE id=?", (pid,))
        return dict(r[0]) if r else None

    def list_patients(self) -> list[dict]:
        rows = self._q("SELECT p.*, (SELECT COUNT(*) FROM sessions s WHERE s.patient_id=p.id) AS n_sessions FROM patients p ORDER BY created DESC")
        return [dict(r) for r in rows]

    # ---- الجلسات
    def create_session(self, patient_id: str, source: str = "web", device: str = "", exam: str = "primary_gaze") -> dict:
        if not self.get_patient(patient_id):
            raise ValueError("unknown patient")
        sid = new_session_id()
        (self.session_dir(sid) / "shots").mkdir(parents=True)
        self._x("INSERT INTO sessions(id,patient_id,created,status,exam,source,device) VALUES(?,?,?,?,?,?,?)", (sid, patient_id, time.time(), "capturing", exam, source, (device or "")[:200]))
        self.audit(sid, "platform", "session_created", {"patient": patient_id, "source": source, "exam": exam})
        return self.get_session(sid)

    def _session_row(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("result", "review"):
            d[k] = json.loads(d[k]) if d.get(k) else None
        return d

    def get_session(self, sid: str, with_shots: bool = True) -> dict | None:
        r = self._q("SELECT * FROM sessions WHERE id=?", (sid,))
        if not r:
            return None
        d = self._session_row(r[0])
        if with_shots:
            d["shots"] = self.list_shots(sid)
        return d

    def list_sessions(self, limit: int = 100, patient_id: str | None = None) -> list[dict]:
        sql = "SELECT s.*, (SELECT COUNT(*) FROM shots h WHERE h.session_id=s.id AND h.accepted=1 AND h.deleted=0) AS n_accepted FROM sessions s"
        args: tuple = ()
        if patient_id:
            sql, args = sql + " WHERE patient_id=?", (patient_id,)
        rows = self._q(sql + " ORDER BY created DESC LIMIT ?", args + (limit,))
        out = []
        for r in rows:
            d = self._session_row(r)
            res = d.get("result") or {}
            d["level"] = (res.get("overall") or {}).get("level")
            d["title"] = (res.get("overall") or {}).get("title")
            d.pop("result", None)
            out.append(d)
        return out

    def set_status(self, sid: str, status: str, result: dict | None = None, error: str | None = None) -> None:
        self._x("UPDATE sessions SET status=?, result=COALESCE(?,result), error=? WHERE id=?", (status, json.dumps(result, ensure_ascii=False) if result is not None else None, error, sid))

    def set_review(self, sid: str, review: dict) -> None:
        self._x("UPDATE sessions SET review=? WHERE id=?", (json.dumps(review, ensure_ascii=False), sid))

    def delete_session(self, sid: str) -> None:
        self._x("DELETE FROM shots WHERE session_id=?", (sid,))
        self._x("DELETE FROM sessions WHERE id=?", (sid,))
        shutil.rmtree(self.session_dir(sid), ignore_errors=True)
        self.audit(None, "platform", "session_deleted", {"session": sid})

    # ---- الصور
    def add_shot(self, sid: str, step: str, file: str, source: str, tier: str | None, accepted: bool, reasons: list[str], metrics: dict) -> dict:
        i = self._x("INSERT INTO shots(session_id,step,file,source,tier,accepted,reasons,metrics,t) VALUES(?,?,?,?,?,?,?,?,?)",
                    (sid, step, file, source, tier, int(accepted), json.dumps(reasons), json.dumps(metrics, default=float), time.time()))
        return self.get_shot(i)

    def _shot(self, r: sqlite3.Row) -> dict:
        d = dict(r)
        d["reasons"], d["metrics"] = json.loads(d["reasons"] or "[]"), json.loads(d["metrics"] or "{}")
        d["accepted"], d["deleted"] = bool(d["accepted"]), bool(d["deleted"])
        return d

    def get_shot(self, shot_id: int) -> dict | None:
        r = self._q("SELECT * FROM shots WHERE id=?", (shot_id,))
        return self._shot(r[0]) if r else None

    def list_shots(self, sid: str, include_deleted: bool = False) -> list[dict]:
        rows = self._q("SELECT * FROM shots WHERE session_id=? " + ("" if include_deleted else "AND deleted=0 ") + "ORDER BY id", (sid,))
        return [self._shot(r) for r in rows]

    def mark_shot_deleted(self, shot_id: int) -> None:
        self._x("UPDATE shots SET deleted=1 WHERE id=?", (shot_id,))

    # ---- اختبارات الشاشة (حدة البصر، قصر النظر)
    def add_screen_test(self, patient_id: str, kind: str, summary: dict, detail: dict) -> dict:
        if not self.get_patient(patient_id):
            raise ValueError("unknown patient")
        i = self._x("INSERT INTO screen_tests(patient_id,kind,created,summary,detail) VALUES(?,?,?,?,?)",
                    (patient_id, kind, time.time(), json.dumps(summary, ensure_ascii=False), json.dumps(detail, ensure_ascii=False, default=float)))
        self.audit(None, "platform", "screen_test_saved", {"test": i, "patient": patient_id, "kind": kind, "level": summary["overall"]["level"]})
        return {"id": i}

    def list_screen_tests(self, patient_id: str | None = None, limit: int = 100) -> list[dict]:
        rows = self._q("SELECT * FROM screen_tests" + (" WHERE patient_id=?" if patient_id else "") + " ORDER BY created DESC LIMIT ?", ((patient_id,) if patient_id else ()) + (limit,))
        return [{**dict(r), "summary": json.loads(r["summary"]), "detail": json.loads(r["detail"] or "{}")} for r in rows]

    # ---- إحصاءات اللوحة
    def stats(self) -> dict:
        s = self._q("SELECT status, COUNT(*) c FROM sessions GROUP BY status")
        levels = {"ok": 0, "refer": 0, "unsure": 0}
        agree = disagree = 0
        for r in self._q("SELECT result, review FROM sessions WHERE status='done'"):
            lv = ((json.loads(r["result"]) if r["result"] else {}).get("overall") or {}).get("level")
            if lv in levels:
                levels[lv] += 1
            if r["review"]:
                v = json.loads(r["review"]).get("verdict")
                agree += v == "agree"
                disagree += v == "disagree"
        by_day = [dict(r) for r in self._q("SELECT strftime('%Y-%m-%d', created, 'unixepoch', 'localtime') AS day, COUNT(*) AS n FROM sessions WHERE created > ? GROUP BY day ORDER BY day", (time.time() - 15 * 86400,))]
        return {"by_day": by_day, "patients": self._q("SELECT COUNT(*) c FROM patients")[0]["c"], "sessions": sum(x["c"] for x in s), "by_status": {x["status"]: x["c"] for x in s},
                "levels": levels, "reviews": {"agree": agree, "disagree": disagree, "n": agree + disagree},
                "shots": {"accepted": self._q("SELECT COUNT(*) c FROM shots h JOIN sessions s ON s.id=h.session_id WHERE h.accepted=1 AND h.deleted=0")[0]["c"], "rejected": self._q("SELECT COUNT(*) c FROM shots h JOIN sessions s ON s.id=h.session_id WHERE h.accepted=0")[0]["c"]}}
