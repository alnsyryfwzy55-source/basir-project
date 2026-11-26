"""سجل تدقيق غير قابل للتعديل لكل جلسة وكل تشغيل (FR-20).

كل سطر JSON يحمل بصمة السطر السابق (SHA-256)، فأي تعديل أو حذف أو إعادة ترتيب يكسر السلسلة
ويكشفه verify(). هذا يكشف العبث ولا يمنعه: الحماية الكاملة تحتاج تخزيناً للقراءة فقط وتوقيعاً
خارجياً (يُقرَّر مع سياسة NFR-06). الصيغة مطابقة لما يكتبه تطبيق التصوير (AuditChain.kt).

صيغة السطر: {"seq":0,"ts":"...","actor":"...","event":"...","detail":{...},"prev":"<hex>","hash":"<hex>"}
hash = SHA-256( prev + "\n" + canonical_json(بدون hash) ).  أول سطر: prev = 64 صفراً.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

GENESIS = "0" * 64


class AuditError(ValueError):
    pass


def canonical(d: dict) -> str:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def entry_hash(prev: str, body: dict) -> str:
    return hashlib.sha256((prev + "\n" + canonical(body)).encode("utf-8")).hexdigest()


def append(path: str | Path, ts: str, actor: str, event: str, detail: dict | None = None) -> dict:
    p = Path(path)
    prev, seq = GENESIS, 0
    if p.exists() and p.stat().st_size:
        last = verify(p)  # لا نُلحق بسجل مكسور
        prev, seq = last["hash"], last["seq"] + 1
    body = {"seq": seq, "ts": ts, "actor": actor, "event": event, "detail": detail or {}, "prev": prev}
    rec = {**body, "hash": entry_hash(prev, body)}
    with p.open("a", encoding="utf-8") as f:
        f.write(canonical(rec) + "\n")
    return rec


def verify(path: str | Path) -> dict:
    """يرجع آخر سجل سليم، أو يرفع AuditError عند أول كسر."""
    prev, seq, last = GENESIS, 0, None
    for i, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise AuditError(f"line {i}: empty line")
        rec = json.loads(line)
        h = rec.pop("hash", None)
        if rec.get("seq") != seq:
            raise AuditError(f"line {i}: sequence broken (expected {seq})")
        if rec.get("prev") != prev:
            raise AuditError(f"line {i}: prev hash mismatch")
        if entry_hash(prev, rec) != h:
            raise AuditError(f"line {i}: content hash mismatch")
        prev, seq, last = h, seq + 1, {**rec, "hash": h}
    if last is None:
        raise AuditError("empty audit log")
    return last
