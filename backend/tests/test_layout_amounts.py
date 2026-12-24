"""Printed amounts reach the parsers whole: ‘ thousands marks and footnote markers (SC-5.32).

Found on real public price lists in the SC-9.14 wide run: EFG Bank prints "CHF 2‘500" (U+2018), stored
as CHF 2; Vontobel prints "CHF 100,000³", whose text layer reads "100,0003", stored as 100.0003.
"""

from __future__ import annotations

import io

import pdfplumber
from reportlab.pdfgen import canvas

from pce.extraction.layout import _digital_lines
from pce.finance.money import parse_amount


def _lines(draw) -> list[str]:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(500, 300))
    draw(c)
    c.save()
    with pdfplumber.open(io.BytesIO(buf.getvalue())) as pdf:
        return [" | ".join(cell.text for cell in ln.cells) for ln in _digital_lines(pdf.pages[0], 1)]


def _marked(c: canvas.Canvas, x: float, y: float, text: str, mark: str) -> None:
    """``text`` at 10 pt, then ``mark`` at 5 pt raised by 4 pt, glued to it."""
    c.setFont("Helvetica", 10)
    c.drawString(x, y, text)
    c.setFont("Helvetica", 5)
    c.drawString(x + c.stringWidth(text, "Helvetica", 10), y + 4, mark)


def test_left_single_quote_thousands_mark_reads_as_one_amount() -> None:
    def draw(c: canvas.Canvas) -> None:
        c.setFont("Helvetica", 10)
        c.drawString(20, 250, "Minimum")
        c.drawString(200, 250, "CHF 2\u2018500 p.a.")

    lines = _lines(draw)
    assert lines == ["Minimum | CHF 2’500 p.a."]
    assert parse_amount("2’500") == 2500


def test_footnote_marker_after_an_amount_or_a_label_is_dropped() -> None:
    def draw(c: canvas.Canvas) -> None:
        c.setFont("Helvetica", 10)
        c.drawString(20, 250, "Minimum amount")
        _marked(c, 200, 250, "CHF 100,000", "3")
        _marked(c, 20, 220, "CALL DEPOSITS", "12")
        c.drawString(200, 220, "0.2500 %")

    lines = _lines(draw)
    assert lines == ["Minimum amount | CHF 100,000", "CALL DEPOSITS | 0.2500 %"]


def test_raised_figures_that_are_not_a_marker_stay() -> None:
    def draw(c: canvas.Canvas) -> None:
        _marked(c, 20, 250, "Note", "1,2")  # a list of markers: left as printed
        c.setFont("Helvetica", 5)
        c.drawString(200, 250, "3")  # a small number on its own, not glued to anything

    lines = _lines(draw)
    assert lines == ["Note1,2 | 3"]


def test_title_in_a_large_font_is_one_cell() -> None:
    """SYNTHETIC page title at 26 pt: its word spaces are wider than a column gap of the 9 pt table under
    it, and are still spaces. The table's columns stay apart."""

    def draw(c: canvas.Canvas) -> None:
        c.setFont("Helvetica", 26)
        c.drawString(20, 250, "SYNTHETIC brokerage fees")
        c.setFont("Helvetica", 9)
        c.drawString(20, 200, "Shares")
        c.drawString(20 + c.stringWidth("Shares", "Helvetica", 9) + 8, 200, "1.00%")

    assert _lines(draw) == ["SYNTHETIC brokerage fees", "Shares | 1.00%"]


def test_amount_after_its_currency_split_by_a_stray_gap_reads_as_one_amount() -> None:
    """SYNTHETIC price list: a justified amount field puts a word gap inside the figure ("€ 1 5,00",
    "€ 30 ,00", "€ 12,5 0", "€ | 10, 00"). After its currency the pieces are one amount; a thousands
    group ("€ 1 500,00") and two figures without a currency stay as printed."""

    def draw(c: canvas.Canvas) -> None:
        c.setFont("Helvetica", 10)
        for k, (label, parts) in enumerate(
            [
                ("Market A", ["0,215% Minimo: EUR", "1", "5,00"]),
                ("Market B", ["0,4% Minimo: EUR", "30", ",00"]),
                ("Market C", ["0,7% Minimo: EUR", "12,5", "0"]),
                ("Market D", ["Minimo: EUR", "1", "500,00"]),
                ("Rows", ["1", "5,00"]),
            ]
        ):
            y = 250 - 20 * k
            c.drawString(20, y, label)
            x = 200.0
            for part in parts:
                c.drawString(x, y, part)
                x += c.stringWidth(part, "Helvetica", 10) + 4.5
        c.drawString(20, 150, "Executed order")
        c.drawString(200, 150, "\u20ac")
        c.drawString(225, 150, "10,")
        c.drawString(225 + c.stringWidth("10,", "Helvetica", 10) + 4.5, 150, "00")

    assert _lines(draw) == [
        "Market A | 0,215% Minimo: EUR 15,00",
        "Market B | 0,4% Minimo: EUR 30,00",
        "Market C | 0,7% Minimo: EUR 12,50",
        "Market D | Minimo: EUR 1 500,00",
        "Rows | 1 5,00",
        "Executed order | € | 10,00",
    ]
