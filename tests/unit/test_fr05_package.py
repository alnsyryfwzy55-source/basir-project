import json
import re

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from core.io.package import PackageError, new_session_id, pack_session, unpack_session


@pytest.fixture(scope="module")
def keys():
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = k.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv, pub


def _src(tmp_path):
    s = tmp_path / "src"; s.mkdir()
    (s / "session.json").write_text('{"x":1}', encoding="utf-8")
    (s / "video.mp4").write_bytes(b"\x00\x01video-bytes" * 1000)
    return s


def test_fr05_roundtrip_and_ciphertext_hides_plaintext(tmp_path, keys):
    priv, pub = keys
    sid = new_session_id()
    pack_session(_src(tmp_path), tmp_path / "pkg", sid, pub)
    assert b"video-bytes" not in (tmp_path / "pkg" / "video.mp4.enc").read_bytes()
    meta = unpack_session(tmp_path / "pkg", tmp_path / "out", priv)
    assert meta["session_id"] == sid
    assert (tmp_path / "out" / "video.mp4").read_bytes() == (tmp_path / "src" / "video.mp4").read_bytes()


def test_fr05_session_id_is_random_and_not_identifying():
    ids = {new_session_id() for _ in range(200)}
    assert len(ids) == 200
    assert all(re.fullmatch(r"S-[0-9a-f]{16}", i) for i in ids)


def test_fr05_tampering_is_detected(tmp_path, keys):
    priv, pub = keys
    pack_session(_src(tmp_path), tmp_path / "pkg", new_session_id(), pub)
    f = tmp_path / "pkg" / "video.mp4.enc"
    b = bytearray(f.read_bytes()); b[40] ^= 1; f.write_bytes(bytes(b))
    with pytest.raises(PackageError):
        unpack_session(tmp_path / "pkg", tmp_path / "out", priv)


def test_fr05_file_cannot_be_moved_to_another_session(tmp_path, keys):
    priv, pub = keys
    pack_session(_src(tmp_path), tmp_path / "a", "S-aaaaaaaaaaaaaaaa", pub)
    meta = json.loads((tmp_path / "a" / "package.json").read_text())
    meta["session_id"] = "S-bbbbbbbbbbbbbbbb"
    (tmp_path / "a" / "package.json").write_text(json.dumps(meta))
    with pytest.raises(PackageError):
        unpack_session(tmp_path / "a", tmp_path / "out", priv)


def test_fr05_wrong_private_key_fails(tmp_path, keys):
    _, pub = keys
    other = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_pem = other.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pack_session(_src(tmp_path), tmp_path / "pkg", new_session_id(), pub)
    with pytest.raises(Exception):
        unpack_session(tmp_path / "pkg", tmp_path / "out", other_pem)
