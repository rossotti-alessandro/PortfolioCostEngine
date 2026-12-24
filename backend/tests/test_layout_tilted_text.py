"""Text placed a hair off the horizontal is read; a watermark across the page is not (SC-5.59)."""

from __future__ import annotations

import math

import pytest

from pce.extraction.layout import read_pdf


def _pdf(degrees: float) -> bytes:
    """One SYNTHETIC line of small text, set at an angle."""
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    stream = f"BT /F1 4 Tf {c:.6f} {s:.6f} {-s:.6f} {c:.6f} 60 700 Tm (Custody fee 599.19) Tj ET"
    stream = f"BT /F1 9 Tf 60 780 Td (A page with enough text to count as digital) Tj ET {stream}".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(out))
        out += str(number).encode() + b" 0 obj\n" + body + b"\nendobj\n"
    start = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % o for o in offsets)
    return out + b"trailer << /Size 6 /Root 1 0 R >>\nstartxref\n" + str(start).encode() + b"\n%%EOF"


@pytest.mark.parametrize(("degrees", "read"), [(0.0, True), (0.03, True), (0.4, True), (45.0, False)])
def test_a_slightly_tilted_line_is_read_and_a_watermark_is_not(degrees: float, read: bool):
    page = read_pdf(_pdf(degrees))[0]
    digital = [ln.text for ln in page.lines if ln.engine == "pdfplumber-text"]
    assert ("Custody fee 599.19" in digital) is read
