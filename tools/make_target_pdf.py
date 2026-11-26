"""يولّد هدف المرحلة 0 (قرصان أسودان 10 ملم، بين مركزيهما 45 ملم) كـPDF متجهي بأبعاد حقيقية، بلا مكتبات.
    python tools/make_target_pdf.py docs/targets/stage0_two_discs_A4.pdf
    python tools/make_target_pdf.py docs/targets/stage0_eye_glint_A4.pdf --eye
يُطبع بحجم 100% (Actual size) على ورق مطفي، ويُتحقق بالمسطرة من شريط الـ100 ملم أسفل الصفحة."""
import sys

MM = 72 / 25.4
W, H = 297 * MM, 210 * MM          # A4 أفقي
K = 0.5522847498                    # ثابت تقريب الدائرة بأربع منحنيات بيزييه


def circle(cx, cy, r):
    cx, cy, r = cx * MM, cy * MM, r * MM
    k = K * r
    return (f"{cx + r:.4f} {cy:.4f} m "
            f"{cx + r:.4f} {cy + k:.4f} {cx + k:.4f} {cy + r:.4f} {cx:.4f} {cy + r:.4f} c "
            f"{cx - k:.4f} {cy + r:.4f} {cx - r:.4f} {cy + k:.4f} {cx - r:.4f} {cy:.4f} c "
            f"{cx - r:.4f} {cy - k:.4f} {cx - k:.4f} {cy - r:.4f} {cx:.4f} {cy - r:.4f} c "
            f"{cx + k:.4f} {cy - r:.4f} {cx + r:.4f} {cy - k:.4f} {cx + r:.4f} {cy:.4f} c f\n")


def build(eye: bool = False) -> bytes:
    cx, cy, sp = 148.5, 115.0, 45.0
    if eye:
        # هدف عين بلمعة مطبوعة (ADR-16): قزحية رمادية قطرها 12 ملم، حدقة سوداء 4.5 ملم، ونقطة بيضاء 0.9 ملم (لمعة)
        # مزاحة (+1.0, +0.6) ملم عن المركز (y للأعلى في PDF). نسخ العين الأيمن والأيسر بينهما 62 ملم.
        c = ""
        for ex in (cx - 31.0, cx + 31.0):
            c += "0.27 g\n" + circle(ex, cy, 6.0) + "0 g\n" + circle(ex, cy, 2.25) + "1 g\n" + circle(ex + 1.0, cy + 0.6, 0.45)
    else:
        c = "0 g\n" + circle(cx - sp / 2, cy, 5.0) + circle(cx + sp / 2, cy, 5.0)
    # شريط تحقق 100 ملم + علامتا طرف
    x0, x1, y = 98.5, 198.5, 40.0
    c += "0 G 0.3 w\n"
    c += f"{x0 * MM:.4f} {y * MM:.4f} m {x1 * MM:.4f} {y * MM:.4f} l S\n"
    for x in (x0, x1):
        c += f"{x * MM:.4f} {(y - 3) * MM:.4f} m {x * MM:.4f} {(y + 3) * MM:.4f} l S\n"
    def text(x, yy, s, size=9):
        return f"BT /F1 {size} Tf {x * MM:.3f} {yy * MM:.3f} Td ({s}) Tj ET\n"
    c += text(98.5, 30, "Verify: this bar must measure exactly 100 mm. Print at 100% / Actual size. No scaling.")
    c += text(98.5, 24, ("Printed eye targets: iris 12 mm grey, pupil 4.5 mm, glint dot 0.9 mm offset (1.0, 0.6) mm; eyes 62 mm apart. Matte paper." if eye else "Two black discs: diameter 10 mm, centre-to-centre 45.0 mm. Matte paper. Fix flat on a rigid board."))
    stream = c.encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W:.3f} {H:.3f}] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>".encode(),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for o in offs:
        out += f"{o:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


if __name__ == "__main__":
    open(sys.argv[1], "wb").write(build(eye="--eye" in sys.argv))
