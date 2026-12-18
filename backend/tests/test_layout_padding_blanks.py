"""Padding blanks drawn over a number do not split it. SYNTHETIC page.

Spreadsheet exports print an accounting-format cell as its digits plus a run of blanks, and place the
blanks from the cell's left edge: the last blank lands on top of the first digit and the text layer reads
"1 3" for 13 and "1 0,000" for 10,000.
"""

import io

from reportlab.pdfgen import canvas

from pce.extraction import layout


def _padded_pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(400, 200))
    c.setFont("Helvetica", 6)
    c.drawString(40, 150, "SYNTHETIC cost")
    for x, text in ((200.0, "13"), (260.0, "10,000")):
        c.drawString(x, 150, text)
        c.drawString(x - 4 * c.stringWidth(" ", "Helvetica", 6), 150, "     ")  # the fifth blank is on the 1
    c.save()
    return buf.getvalue()


def test_blank_drawn_over_a_digit_is_no_word_break() -> None:
    pages = layout.read_pdf(_padded_pdf())
    assert [c.text for c in pages[0].lines[0].cells] == ["SYNTHETIC cost", "13", "10,000"]
