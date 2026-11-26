"""تعبئة الجلسة مشفرة للرفع (FR-05, NFR-06).

- معرّف الجلسة عشوائي (لا وقت ولا اسم ولا جهاز): new_session_id().
- كل ملف يُشفَّر بـ AES-256-GCM بمفتاح بيانات عشوائي، والمفتاح يُغلَّف بمفتاح RSA عام للمختبر
  (RSA-OAEP، SHA-256). المفتاح الخاص يبقى على الحاسوب ولا يوجد في الهاتف.
- اسم الملف ومعرّف الجلسة يدخلان في البيانات المصاحبة (AAD) فلا يُنقل ملف إلى جلسة أخرى.
- الصيغة: nonce(12) || ciphertext||tag. الغلاف: key.wrap (RSA-OAEP للمفتاح 32 بايت).
المفتاح العام وسياسة الاحتفاظ والحذف قرارات مفتوحة (NFR-06): هذه الوحدة آلية فقط.
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
from pathlib import Path

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

_OAEP = padding.OAEP(mgf=padding.MGF1(hashes.SHA256()), algorithm=hashes.SHA256(), label=None)


class PackageError(ValueError):
    pass


def new_session_id() -> str:
    return "S-" + secrets.token_hex(8)


def _aad(session_id: str, name: str) -> bytes:
    return f"{session_id}\n{name}".encode("utf-8")


def encrypt_file(key: bytes, session_id: str, name: str, plaintext: bytes) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, plaintext, _aad(session_id, name))


def decrypt_file(key: bytes, session_id: str, name: str, blob: bytes) -> bytes:
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], _aad(session_id, name))
    except Exception as e:  # InvalidTag
        raise PackageError(f"decryption failed for {name}: wrong key, tampered data or wrong session") from e


def wrap_key(public_pem: bytes, key: bytes) -> bytes:
    return serialization.load_pem_public_key(public_pem).encrypt(key, _OAEP)


def unwrap_key(private_pem: bytes, wrapped: bytes) -> bytes:
    return serialization.load_pem_private_key(private_pem, password=None).decrypt(wrapped, _OAEP)


def pack_session(src: Path, dst: Path, session_id: str, public_pem: bytes) -> dict:
    """يشفّر كل ملفات المجلد src إلى dst ويكتب package.json بالبصمات (قبل التشفير) وحجومها."""
    dst.mkdir(parents=True, exist_ok=True)
    key = AESGCM.generate_key(256)
    files = []
    for f in sorted(p for p in src.iterdir() if p.is_file()):
        data = f.read_bytes()
        (dst / (f.name + ".enc")).write_bytes(encrypt_file(key, session_id, f.name, data))
        files.append({"name": f.name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    (dst / "key.wrap").write_bytes(wrap_key(public_pem, key))
    meta = {"schema_version": "1.0", "session_id": session_id, "cipher": "AES-256-GCM", "key_wrap": "RSA-OAEP-SHA256",
            "files": files}
    (dst / "package.json").write_text(json.dumps(meta, indent=1, sort_keys=True), encoding="utf-8")
    return meta


def unpack_session(pkg: Path, out: Path, private_pem: bytes) -> dict:
    meta = json.loads((pkg / "package.json").read_text(encoding="utf-8"))
    key = unwrap_key(private_pem, (pkg / "key.wrap").read_bytes())
    out.mkdir(parents=True, exist_ok=True)
    for f in meta["files"]:
        data = decrypt_file(key, meta["session_id"], f["name"], (pkg / (f["name"] + ".enc")).read_bytes())
        if hashlib.sha256(data).hexdigest() != f["sha256"] or len(data) != f["bytes"]:
            raise PackageError(f"hash mismatch for {f['name']}")
        (out / f["name"]).write_bytes(data)
    return meta
