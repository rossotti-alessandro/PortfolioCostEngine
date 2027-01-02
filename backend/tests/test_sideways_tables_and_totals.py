"""Sideways tables, two figures in one column, kinds of holdings and sub-totals (SC-5.95). SYNTHETIC."""

import io
from decimal import Decimal as D

import pytest
from reportlab.pdfgen import canvas

from pce.extraction import blocks, columns, holdings, turned
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.parsers import extract

NAMES = [f"{n} SYNTHETIC FUND" for n in ("ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON", "ZETA")]


def _pdf(turn: int) -> bytes:
    """One page 595 x 842 whose table runs up (90) or down (-90) the page, or across (0)."""
    out = io.BytesIO()
    c = canvas.Canvas(out, pagesize=(595, 842))
    c.setFont("Helvetica", 8)
    if turn == 90:
        c.translate(595, 0)
        c.rotate(90)
    elif turn == -90:
        c.translate(0, 842)
        c.rotate(-90)
    top = 540 if turn else 780
    c.drawString(40, top, "Portfolio valuation as of 31.12.2025 in USD")
    for x, title in ((40, "Security"), (300, "Quantity"), (380, "Price"), (460, "Market Value")):
        c.drawString(x, top - 30, title)
    for i, name in enumerate(NAMES):
        y = top - 50 - 16 * i
        c.drawString(40, y, name)
        for x, text in ((340, f"{100 + i}.00"), (410, "12.50"), (510, f"{(100 + i) * 12.5:,.2f}")):
            c.drawRightString(x, y, text)
    c.save()
    return out.getvalue()


@pytest.mark.parametrize("turn", [90, -90])
def test_a_table_printed_sideways_is_read_and_the_evidence_stays_on_the_page(turn: int) -> None:
    result, pages = extract("synthetic.pdf", _pdf(turn))
    held = [f for f in result.facts if f.kind == "position"]
    assert [D(f.value) for f in held] == [(100 + i) * D("12.5") for i in range(len(NAMES))]
    assert (pages[0].width, pages[0].height) == (595, 842)
    for i, f in enumerate(held):
        assert (f.evidence.page_width, f.evidence.page_height) == (595, 842)
        x0, y0, x1, y1 = f.evidence.bbox
        assert y1 - y0 > 400 and x1 - x0 < 20  # a line that runs along the page
        down = 540 - 50 - 16 * i  # of the turned page, from its bottom
        assert x0 - 3 <= (595 - down if turn == 90 else down) <= x1 + 3


def test_an_upright_page_is_left_alone() -> None:
    data = _pdf(0)
    assert turned.upright(data) == (data, {})


def _page(rows: list[tuple[float, list[tuple[float, str]]]], number: int = 1) -> PageInfo:
    """Lines as (top, cells), cells as (left edge, text); figures end 50 points right of their edge."""
    lines = []
    for top, row in rows:
        cells = []
        for x, text in row:
            figure = text[:1].isdigit() or text[:1] in "£-("
            box = (x + 50 - 5 * len(text), top, x + 50, top + 5) if figure else (x, top, x + 90, top + 5)
            cells.append(Cell(text, box))
        lines.append(Line(number, cells, "pdfplumber-text"))
    return PageInfo(number, 792, 792, "pdfplumber-text", lines)


def test_the_price_under_the_value_is_read_without_white_space_between_holdings() -> None:
    rows: list[tuple[float, list[tuple[float, str]]]] = [
        (20, [(400, "Total Cost/"), (520, "Market Value/")]),
        (32, [(20, "Quantity"), (90, "Symbol"), (200, "Security"), (400, "Unit Cost"), (520, "Price")]),
    ]
    for i, name in enumerate(NAMES):
        q = 100 + i
        rows += [
            (
                50 + 24.0 * i,
                [
                    (20, f"{q}"),
                    (90, f"SY{'ABCDEF'[i]}"),
                    (200, name),
                    (400, f"{q * 10:,}"),
                    (520, f"{q * 25:,}"),
                ],
            ),
            (62 + 24.0 * i, [(400, "10.00"), (520, "25.00")]),
        ]
    one, _ = blocks.joined(_page(rows))
    read = holdings.read_page(one)
    assert [(r.name, r.value) for r in read] == [(n, (100 + i) * D(25)) for i, n in enumerate(NAMES)]


KIND_ROWS = [("ABS", 9), ("AGENCY", 8), ("LGIP", 7), ("MMFUND", 6)]


@pytest.mark.parametrize(("title", "count"), [("Security Type", 0), ("Security", 4)])
def test_kinds_of_holdings_are_no_holdings(title: str, count: int) -> None:
    rows = [(20.0, [(40, title), (200, "Par Value"), (320, "Market Value")])]
    rows += [
        (40 + 12.0 * i, [(40, n), (200, f"{k}00,000.00"), (320, f"{k}00,000.00")])
        for i, (n, k) in enumerate(KIND_ROWS)
    ]
    page = _page(rows)
    assert len(columns.add_confirmed(page, holdings.read_page(page), ())) == count


def test_a_line_that_ends_with_sub_total_closes_the_list() -> None:
    rows = [(20.0, [(40, "Holding"), (200, "Cost"), (320, "Market Value")])]
    for i in range(16):
        cells = [
            (40, f"THETA{chr(65 + i)} SYNTHETIC"),
            (200, f"{1500 + 3 * i:,}.00"),
            (320, f"{2000 + i:,}.00"),
        ]
        rows.append((40 + 12.0 * i, cells))
    rows.append((252.0, [(40, "Security Type Sub-Total"), (200, "24,360.00"), (320, "32,120.00")]))
    (read,) = columns.listed([_page(rows)]).values()
    assert [r.value for r in read] == [D(2000 + i) for i in range(16)]
