"""Boxes on a page whose crop box is smaller than its media box lie on the printed figure (SC-5.65).
SYNTHETIC pages."""

from __future__ import annotations

import io

import numpy as np
import pypdf
import pytest
from pypdf.generic import RectangleObject
from reportlab.pdfgen import canvas

from pce.extraction import layout


def _pdf(crop: tuple[int, ...] | None = None, media: tuple[int, ...] | None = None, rotate: int = 0) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(2, 5, "printer mark")
    for i in range(8):
        c.drawString(120, 600 - 20 * i, "Custody fee of a sample account")
    c.setFont("Helvetica", 24)
    c.drawString(300, 700, "1.25%")
    c.save()
    page = pypdf.PdfReader(io.BytesIO(buf.getvalue())).pages[0]
    if media:
        page.mediabox = RectangleObject(media)
        page.cropbox = RectangleObject(media)
    if crop:
        page.cropbox = RectangleObject(crop)
    if rotate:
        page.rotate(rotate)
    out = pypdf.PdfWriter()
    out.add_page(page)
    buf = io.BytesIO()
    out.write(buf)
    return buf.getvalue()


def _ink_share(data: bytes, box: tuple[float, float, float, float]) -> float:
    """The share of dark dots inside a box of the page picture, as a viewer draws it."""
    pdf = layout.open_pdfium(data)
    img = np.asarray(pdf[0].render(scale=1).to_pil().convert("L"))
    pdf.close()
    x0, y0, x1, y1 = (round(v) for v in box)
    return float((img[y0:y1, x0:x1] < 128).mean())


@pytest.mark.parametrize(
    "boxes",
    [
        {},
        {"crop": (28, 61, 567, 781)},
        {"media": (28, 61, 567, 781)},
        {"crop": (28, 61, 567, 781), "rotate": 90},
        {"crop": (28, 61, 567, 781), "rotate": 270},
        {"crop": (28, 61, 900, 900)},  # larger than the paper: the paper is shown
    ],
)
def test_the_box_of_a_figure_lies_on_the_figure(boxes: dict) -> None:
    data = _pdf(**boxes)
    with layout.open_plumber(data) as pdf:
        page = pdf.pages[0]
        chars = [ch for ch in page.chars if ch["size"] > 20 or ch["height"] > 20 or ch["width"] > 20]
        size = (page.width, page.height)
    box = (
        min(c["x0"] for c in chars),
        min(c["top"] for c in chars),
        max(c["x1"] for c in chars),
        max(c["bottom"] for c in chars),
    )
    pdf = layout.open_pdfium(data)
    assert size == pytest.approx(pdf[0].get_size(), abs=0.1)
    pdf.close()
    assert _ink_share(data, box) > 0.1
    shifted = (box[0] + 80, box[1] + 80, box[2] + 80, box[3] + 80)
    assert _ink_share(data, shifted) < 0.05


def test_text_outside_the_shown_page_is_not_read() -> None:
    texts = [ln.text for ln in layout.read_pdf(_pdf(crop=(28, 61, 567, 781)))[0].lines]
    assert "1.25%" in texts
    assert not any("printer" in t for t in texts)
    assert any("printer" in ln.text for ln in layout.read_pdf(_pdf())[0].lines)
