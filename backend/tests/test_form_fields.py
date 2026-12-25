"""Figures typed into PDF form fields are read as cells at the field's box (SC-5.42). SYNTHETIC pages."""

import io
import shutil

import pypdfium2
import pytest
from reportlab.pdfgen import canvas

from pce.evaluation.factory import corpus
from pce.extraction import layout, verify
from pce.extraction.finder import find_fees


def _form_pdf(printed_too: bool = False) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(60, 760, "SYNTHETIC cost report")
    c.drawString(60, 700, "Management fee")
    c.acroForm.textfield(name="fee", value="1,25 %", x=300, y=695, width=80, height=16, forceBorder=True)
    if printed_too:  # a flattened form keeps the widget and also prints its value as page text
        c.drawString(304, 700, "1,25 %")
    c.drawString(60, 670, "Custody fee")
    c.acroForm.textfield(name="empty", value="", x=300, y=665, width=80, height=16, forceBorder=True)
    c.save()
    return buf.getvalue()


def _fee_row(data: bytes) -> list[str]:
    page = layout.read_pdf(data)[0]
    return [c.text for ln in page.lines if "Management" in ln.text for c in ln.cells]


def _dark(pdf: pypdfium2.PdfDocument) -> int:
    """Dark pixels inside the filled field's box on the rendered page."""
    img = pdf[0].render(scale=2).to_pil().convert("L").crop((600, 262, 760, 294))
    return sum(1 for v in img.tobytes() if v < 100)


def test_filled_form_field_is_a_cell_on_its_row() -> None:
    page = layout.read_pdf(_form_pdf())[0]
    row = next(ln for ln in page.lines if "Management" in ln.text)
    assert [c.text for c in row.cells] == ["Management fee", "1,25 %"]
    assert row.cells[1].bbox == (300.0, 131.0, 380.0, 147.0)  # the field's /Rect, origin top-left
    assert [c.text for ln in page.lines if "Custody" in ln.text for c in ln.cells] == ["Custody fee"]
    fees = [f for f in find_fees([page]) if f.value == "1.25"]
    assert fees and fees[0].field == "rate_pct" and "Management fee" in fees[0].label


def test_field_value_already_printed_is_not_read_twice() -> None:
    assert _fee_row(_form_pdf(printed_too=True)) == ["Management fee", "1,25 %"]


def test_single_page_copy_keeps_form_values() -> None:
    one = corpus._one_page(_form_pdf(), 1)
    assert _fee_row(one) == ["Management fee", "1,25 %"]
    assert _dark(pypdfium2.PdfDocument(one)) > _dark(pypdfium2.PdfDocument(_form_pdf())) + 20


def test_page_image_shows_form_values() -> None:
    # the value's glyphs are in the picture only when the form is set up before rendering
    assert _dark(layout.open_pdfium(_form_pdf())) > _dark(pypdfium2.PdfDocument(_form_pdf())) + 20


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="no Tesseract on this machine")
def test_second_reader_sees_form_values() -> None:
    """Without the form drawn it read an empty box, so every figure typed into a form went to a person."""
    data = _form_pdf()
    fee = next(f for f in find_fees(layout.read_pdf(data)) if f.value == "1.25")
    read = verify.second_reading(data, [fee])
    assert read and read[0].lines[0].text.replace(",", ".") == "1.25 %"


def test_a_note_with_broken_text_does_not_stop_the_reading() -> None:
    """Seen in two public price lists (SC-5.56): a link note whose UTF-16 text is cut in half."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.drawString(60, 700, "SYNTHETIC price list: Management fee 1,25 % of the assets")
    c.textAnnotation("XNOTE", Rect=[60, 600, 80, 620])
    c.save()
    data = buf.getvalue()
    assert data.count(b"XNOTE") == 1
    broken = data.replace(b"XNOTE", b"\xfe\xff\x00AB")
    assert "Management fee" in layout.read_pdf(broken)[0].lines[0].text
