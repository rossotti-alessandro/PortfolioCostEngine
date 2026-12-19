"""Text drawn twice for fake bold is read once (SC-5.38). SYNTHETIC page."""

import io

from reportlab.pdfgen import canvas

from pce.extraction import layout


def _doubled_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(400, 200))
    c.setFont("Helvetica", 10)
    for dx in (0, 0.3):  # the same line twice, a fraction of a point apart: "fake bold"
        c.drawString(40 + dx, 150, "Depotgebühr")
        c.drawString(200 + dx, 150, "0.30 %")
    c.drawString(40, 100, "SYNTHETIC")
    c.save()
    return buf.getvalue()


def test_text_drawn_twice_is_read_once() -> None:
    pages = layout.read_pdf(_doubled_pdf())
    top = min(pages[0].lines, key=lambda ln: ln.bbox[1])
    assert [c.text for c in top.cells] == ["Depotgebühr", "0.30 %"]
