"""A fee table whose text was converted to vector outlines has no characters; the reader finds the block
and reads it with OCR. SYNTHETIC pages: glyph outlines drawn from the Vera font that ships with reportlab."""

import io
import os

import pdfplumber
import pytest
import reportlab
from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from reportlab.pdfgen import canvas

from pce.extraction import layout

FONT = os.path.join(os.path.dirname(reportlab.__file__), "fonts", "Vera.ttf")
ROWS = [
    ("SYNTHETIC custody fee", "0.25 %"),
    ("Order commission", "8.00 EUR"),
    ("Minimum per order", "1.50 EUR"),
]


class _PathPen(BasePen):
    def __init__(self, glyphs, path, x: float, y: float, scale: float) -> None:
        super().__init__(glyphs)
        self.path, self.x, self.y, self.s = path, x, y, scale

    def _p(self, pt):
        return self.x + pt[0] * self.s, self.y + pt[1] * self.s

    def _moveTo(self, pt):
        self.path.moveTo(*self._p(pt))

    def _lineTo(self, pt):
        self.path.lineTo(*self._p(pt))

    def _curveToOne(self, p1, p2, p3):
        self.path.curveTo(*self._p(p1), *self._p(p2), *self._p(p3))

    def _closePath(self):
        self.path.close()


def _outlined(c: canvas.Canvas, font: TTFont, text: str, x: float, y: float, size: float = 9.0) -> None:
    """Draw ``text`` as one filled path per glyph, as a designer's 'convert text to outlines' does."""
    glyphs, cmap, scale = font.getGlyphSet(), font.getBestCmap(), size / font["head"].unitsPerEm
    for ch in text:
        name = cmap.get(ord(ch))
        if name is None:
            continue
        if ch != " ":
            path = c.beginPath()
            glyphs[name].draw(_PathPen(glyphs, path, x, y, scale))
            c.drawPath(path, stroke=0, fill=1)
        x += glyphs[name].width * scale


def _page(logo_text: bool = False, top: float = 600) -> bytes:
    font = TTFont(FONT)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(60, 680, "SYNTHETIC price list: trading commissions")
    for i, (label, value) in enumerate(ROWS):
        _outlined(c, font, label, 60, top - 22 * i)
        _outlined(c, font, value, 330, top - 22 * i)
    if logo_text:  # the same outlines with the text layer printed on top: fake bold, nothing to OCR
        for i, (label, _value) in enumerate(ROWS):
            c.drawString(60, 600 - 22 * i, label)
    c.save()
    return buf.getvalue()


def test_block_of_glyph_outlines_without_characters_is_found() -> None:
    with pdfplumber.open(io.BytesIO(_page())) as pdf:
        (box,) = layout._outlined_text(pdf.pages[0])
    x0, y0, x1, y1 = box  # rows at baselines 600..556 (bottom-up) are 242..286 from the top
    assert x0 < 62 and x1 > 360 and y0 < 236 and 286 < y1 < 300  # labels and values: one band


def test_outlines_under_printed_text_and_a_letterhead_logo_are_left_alone() -> None:
    with pdfplumber.open(io.BytesIO(_page(top=815))) as pdf:  # ends in the top 15% of the page
        assert layout._outlined_text(pdf.pages[0]) == []
    with pdfplumber.open(io.BytesIO(_page(logo_text=True))) as pdf:
        assert layout._outlined_text(pdf.pages[0]) == []
    with pdfplumber.open(io.BytesIO(_page(logo_text=True))) as pdf:  # value column alone: too few glyphs
        page = pdf.pages[0]
        assert len([c for c in page.curves if c["x0"] > 300]) < layout.OUTLINE_MIN_GLYPHS


@pytest.mark.ocr
def test_outlined_fee_table_is_read_with_ocr_evidence() -> None:
    page = layout.read_pdf(_page())[0]
    ocr = [ln for ln in page.lines if ln.engine in layout.OCR_ENGINES]
    text = " ".join(ln.text for ln in ocr)
    assert "commission" in text.lower() and "8.00" in text and "0.25" in text
