"""Tables drawn with ruling lines give each figure its row, column and section (SYNTHETIC PDFs)."""

from __future__ import annotations

import io

from reportlab.pdfgen import canvas

from pce.extraction import ruled, tablemodel
from pce.extraction.layout import read_pdf
from pce.extraction.numbers import find_numbers

H = 800


def _pdf(*pages: list[list]) -> bytes:
    """Each page is a list of cells (x0, y0, x1, y1, "text / next line"), top-left origin, borders drawn."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(600, H))
    for cells in pages:
        c.setFont("Helvetica", 8)
        c.drawString(40, H - 30, "SYNTHETIC price book, no real bank, made for a test")
        for x0, y0, x1, y1, text in cells:
            c.rect(x0, H - y1, x1 - x0, y1 - y0)
            for k, line in enumerate(text.split(" / ")):
                c.drawString(x0 + 3, H - y0 - 10 - 10 * k, line)
        c.showPage()
    c.save()
    return buf.getvalue()


def _grid(top: float, rows: list[list[str]], heights: list[float]) -> list[list]:
    xs = [40, 220, 300, 380, 460]
    out, y = [], top
    for texts, h in zip(rows, heights, strict=True):
        out += [[xs[k], y, xs[k + 1], y + h, t] for k, t in enumerate(texts)]
        y += h
    return out


def _context(data: bytes, page: int, text: str) -> tablemodel.Context | None:
    pages = read_pdf(data)
    box = next(c.bbox for ln in pages[page - 1].lines for c in ln.cells if text in c.text)
    return ruled.context(ruled.read(data, pages)[page], box)


def test_a_header_wrapped_in_its_cell_is_one_title_and_a_split_word_is_whole():
    rows = [["Balance", "Bond / funds", "Obli- / gationer"], ["0 - 499", "0.40%", "0.80%"]]
    ctx = _context(_pdf(_grid(100, rows, [30, 16])), 1, "0.80%")
    assert ctx is not None
    assert ctx.columns == ("Obligationer",) and ctx.rows == ("0 - 499",) and ctx.unit == "%"


def test_each_line_of_a_stack_of_figures_takes_its_own_label_line_and_unit():
    rows = [
        ["Danish shares / -minimum", "% / Kr.", "0,15 / 40,00"],
        ["Bonds / -minimum", "% / Kr.", "0,10 / 45,00"],
    ]
    data = _pdf(_grid(100, rows, [26, 26]))
    rate, floor = _context(data, 1, "0,10"), _context(data, 1, "45,00")
    assert rate is not None and rate.rows == ("Bonds",) and rate.unit == "%"
    assert floor is not None and floor.rows == ("Bonds -minimum",) and floor.unit == ""


def test_two_figures_in_one_cell_keep_their_own_unit():
    rows = [["Cost", "Amount and rate", "Other"], ["One-off charges", "1,000 1.00%", "5.00"]]
    ctx = _context(_pdf(_grid(100, rows, [16, 16])), 1, "1,000")
    assert ctx is not None and ctx.unit == ""  # the "%" belongs to 1.00, not to 1,000


def test_a_table_continued_on_the_next_page_keeps_the_header_of_the_page_before():
    first = [["Fund", "Code", "Ongoing fee"], ["Fund A", "AA1", "0.52%"]]
    data = _pdf(
        _grid(100, first, [16, 16]),
        _grid(60, [["Fund B", "BB2", "0.82%"], ["Fund C", "CC3", "0.83%"]], [16, 16]),
    )
    ctx = _context(data, 2, "0.83%")
    assert ctx is not None and ctx.columns == ("Ongoing fee",) and ctx.rows[0] == "Fund C"


def test_no_header_is_carried_when_the_columns_differ():
    first = [["Fund", "Code", "Ongoing fee"], ["Fund A", "AA1", "0.52%"]]
    other = [
        [70, 60, 330, 76, "Bond"],
        [330, 60, 500, 76, "1.10%"],
        [70, 76, 330, 92, "Share"],
        [330, 76, 500, 92, "1.20%"],
    ]
    ctx = _context(_pdf(_grid(100, first, [16, 16]), other), 2, "1.20%")
    assert ctx is not None and ctx.columns == ()


def test_a_page_without_rules_has_no_table():
    data = _pdf([])
    assert ruled.read(data, read_pdf(data)) == {}


def test_a_rate_with_a_floor_in_one_cell_is_a_fee_for_a_person_to_confirm():
    rows = [
        ["Operation", "Account", "Pension"],
        ["Transfer to another holder", "0,3% of the value, / min. 50,00 EUR", "x"],
    ]
    data = _pdf(_grid(100, rows, [16, 26]))
    pages = read_pdf(data)
    got = tablemodel.locate(pages, ruled.read(data, pages), [], False, ruled.context, "ruled_table")
    assert {(f.field, f.value, f.currency) for f in got} == {
        ("rate_pct", "0.3", None),
        ("amount", "50.00", "EUR"),
    }
    assert all(f.review.status == "needs_review" and f.review.reasons == ["ruled_table_only"] for f in got)


def test_kr_before_an_amount_is_money_without_a_guessed_currency():
    n = find_numbers("kr. 554")[0]
    assert n.priced and n.formatted and n.currency is None and str(n.value) == "554"
