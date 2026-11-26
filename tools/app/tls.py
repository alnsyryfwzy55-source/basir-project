"""شهادة TLS ذاتية التوقيع لتشغيل الكاميرا من متصفح الهاتف على الشبكة المحلية (getUserMedia يتطلب اتصالاً آمناً).

المتصفح سيحذّر مرة واحدة («غير موثوق»)؛ يقبلها المستخدم يدوياً. للتجربة والعرض داخل الشبكة المحلية فقط، لا للإنتاج.
"""
from __future__ import annotations

import datetime
import ipaddress
import ssl
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def ensure_cert(dirpath: Path, ips: list[str]) -> tuple[Path, Path]:
    dirpath.mkdir(parents=True, exist_ok=True)
    crt, key = dirpath / "basir.crt", dirpath / "basir.key"
    if crt.exists() and key.exists():
        have = x509.load_pem_x509_certificate(crt.read_bytes())
        san = have.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        known = {str(i) for i in san.get_values_for_type(x509.IPAddress)}
        if set(ips) <= known and have.not_valid_after_utc > datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(days=7):
            return crt, key
    k = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "basir.local")])
    now = datetime.datetime.now(datetime.timezone.utc)
    sans = [x509.DNSName("localhost"), x509.DNSName("basir.local")] + [x509.IPAddress(ipaddress.ip_address(i)) for i in dict.fromkeys(["127.0.0.1", *ips])]
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(k.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1)).not_valid_after(now + datetime.timedelta(days=365))
            .add_extension(x509.SubjectAlternativeName(sans), critical=False).sign(k, hashes.SHA256()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    key.write_bytes(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL, serialization.NoEncryption()))
    key.chmod(0o600)
    return crt, key


def wrap_server(srv, crt: Path, key: Path) -> None:
    """TLS لكل اتصال داخل خيطه لا في حلقة القبول.

    لفّ مقبس الاستماع نفسه يجعل المصافحة تجري في accept() على الخيط الرئيسي، فيكفي اتصال استباقي فارغ من كروم (preconnect)
    ليجمّد الخادم كله وتفشل طلبات أخرى («Failed to fetch dynamically imported module»). هنا المصافحة في خيط الطلب بمهلة قصيرة.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(str(crt), str(key))
    orig_finish = srv.finish_request

    def finish_request(request, client_address):
        try:
            request.settimeout(10)                                               # مهلة المصافحة: اتصال لا يتكلم يُترك دون أن يعطّل غيره
            tls = ctx.wrap_socket(request, server_side=True)
        except (ssl.SSLError, OSError):
            return
        try:
            tls.settimeout(60)
            orig_finish(tls, client_address)
        finally:
            try:
                tls.close()
            except OSError:
                pass

    srv.finish_request = finish_request
