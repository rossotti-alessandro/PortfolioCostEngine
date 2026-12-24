"""A fee table pasted into a digital page as a picture is read, not skipped (SC-5.12). SYNTHETIC pages."""

import io

import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from pce.extraction import layout
from pce.extraction.finder import find_fees

ROWS = [("Depotgebühr", "0,25 %"), ("Verwaltungsgebühr", "1,10 %"), ("Transaktionskosten", "48,00 EUR")]


def _table_picture() -> Image.Image:
    img = Image.new("RGB", (1200, 400), "white")
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=40)
    for i, (label, value) in enumerate(ROWS):
        draw.text((30, 40 + 110 * i), label, fill="black", font=font)
        draw.text((850, 40 + 110 * i), value, fill="black", font=font)
    return img


def _page(picture: Image.Image, width: float, height: float, caption: bool = False) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(60, 780, "SYNTHETIC Kosteninformation: die Kosten Ihres Depots im Überblick")
    c.drawImage(ImageReader(picture), 60, 600 - height, width=width, height=height)
    if caption:  # text printed over the picture: the picture is a background, its content is already text
        c.drawString(80, 600 - height / 2, "Depotgebühr 0,25 %")
    c.save()
    return buf.getvalue()


@pytest.mark.ocr
def test_fee_table_in_a_picture_is_read_with_ocr_evidence() -> None:
    page = layout.read_pdf(_page(_table_picture(), 360, 120))[0]
    assert page.engine == "pdfplumber-text"
    ocr = [ln for ln in page.lines if ln.engine in layout.OCR_ENGINES]
    assert len(ocr) == 3 and all(len(ln.cells) == 2 for ln in ocr)
    x0, y0, x1, y1 = ocr[0].bbox  # in page points, inside the picture's box (60..420 x 242..362)
    assert 60 <= x0 < x1 <= 420 and 242 <= y0 < y1 <= 362
    fees = {f.value: f for f in find_fees([page])}
    assert {"0.25", "1.10", "48.00"} <= set(fees)
    assert fees["0.25"].evidence.engine in layout.OCR_ENGINES and "Depotgeb" in fees["0.25"].label


def test_small_pictures_and_pictures_under_text_are_not_sent_to_ocr(monkeypatch) -> None:
    def no_ocr(*_a, **_k):
        raise AssertionError("OCR must not run")

    monkeypatch.setattr(layout, "_read_image", no_ocr)
    for data in (_page(_table_picture(), 90, 30), _page(_table_picture(), 360, 120, caption=True)):
        assert all(ln.engine == "pdfplumber-text" for ln in layout.read_pdf(data)[0].lines)
