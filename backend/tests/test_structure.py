"""Document structure tree: running heads, section tree, tables with columns and parent rows (SC-5.37).

Pages are drawn with reportlab, so every expected answer is known exactly. All content is SYNTHETIC.
"""

from __future__ import annotations

import io

from reportlab.pdfgen import canvas

from pce.extraction.layout import read_pdf
from pce.extraction.structure import DocStructure, build

W, H = 595, 842


def _doc(*pages) -> tuple[list, DocStructure]:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    for n, draw in enumerate(pages, start=1):
        c.setFont("Helvetica", 8)
        c.drawString(50, H - 30, "SYNTHETIC Example Bank AG - Tariff 2026")
        c.drawString(W - 90, 30, f"Page {n} of {len(pages)}")
        draw(c)
        c.showPage()
    c.save()
    read = read_pdf(buf.getvalue())
    return read, build(read)


def _find(pages, text: str) -> tuple[int, int]:
    for p in pages:
        for i, ln in enumerate(p.lines):
            if ln.text.startswith(text):
                return p.number, i
    raise AssertionError(f"{text!r} not read")


def _row(
    c: canvas.Canvas, y: float, label: str, rate: str, amount: str, x: float = 60, bold: bool = False
) -> None:
    c.setFont("Helvetica-Bold" if bold else "Helvetica", 10)
    c.drawString(x, y, label)
    if rate:
        c.drawRightString(330, y, rate)
    if amount:
        c.drawRightString(470, y, amount)


def _fees(c: canvas.Canvas) -> None:
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 760, "1. Fees and charges")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 730, "1.1 Custody")
    c.setFont("Helvetica", 10)
    c.drawString(50, 710, "Fees are charged quarterly on the average value of the account.")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(60, 680, "Service")
    c.drawRightString(330, 680, "Rate p.a.")
    c.drawRightString(470, 680, "Minimum CHF")
    _row(c, 662, "Custody of securities", "", "", bold=True)
    _row(c, 646, "Swiss securities", "0.20%", "250.00", x=72)
    _row(c, 630, "Foreign securities", "0.25%", "300.00", x=72)
    _row(c, 614, "Structured products", "0.30%", "300.00", x=72)
    _row(c, 598, "Total custody", "", "850.00")
    _row(c, 582, "Account keeping", "", "120.00")
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 540, "1.2 Example")
    c.setFont("Helvetica", 10)
    c.drawString(50, 520, "For a portfolio of CHF 500'000 the custody fee is CHF 1'000.")
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, 470, "2. Transactions")
    _row(c, 440, "Swiss shares", "0.80%", "80.00")
    _row(c, 424, "Foreign shares", "1.00%", "100.00")
    _row(c, 408, "Bonds", "0.50%", "50.00")


def _carry_on(c: canvas.Canvas) -> None:
    _row(c, 780, "Funds", "0.60%", "60.00")
    _row(c, 764, "Structured notes", "0.75%", "75.00")
    _row(c, 748, "Precious metals", "0.90%", "90.00")


def test_running_head_and_page_number_are_page_regions() -> None:
    pages, ds = _doc(_fees, _carry_on)
    for p in pages:
        head = _find([p], "SYNTHETIC Example Bank")
        foot = _find([p], f"Page {p.number}")
        assert ds.info(*head).region == "header"
        assert ds.info(*foot).region == "footer"
    assert ds.info(*_find(pages, "Fees are charged")).region == "body"


def test_sections_nest_by_numbering_and_hold_their_lines() -> None:
    pages, ds = _doc(_fees)
    assert ds.section_path(*_find(pages, "Fees are charged")) == ["1. Fees and charges", "1.1 Custody"]
    assert ds.section_path(*_find(pages, "For a portfolio")) == ["1. Fees and charges", "1.2 Example"]
    swiss_shares = _find(pages, "Swiss shares")
    assert ds.section_path(*swiss_shares) == ["2. Transactions"]
    top = [s for s in ds.sections if s.parent is None]
    assert [s.title for s in top] == ["1. Fees and charges", "2. Transactions"]


def test_table_columns_carry_their_header() -> None:
    pages, ds = _doc(_fees)
    page, line = _find(pages, "Foreign securities")
    info = ds.info(page, line)
    assert info.table is not None
    assert ds.column_header(page, line, 1) == "Rate p.a."
    assert ds.column_header(page, line, 2) == "Minimum CHF"
    assert ds.info(*_find(pages, "Fees are charged")).table is None


def test_indented_rows_are_children_of_the_group_and_total_closes_it() -> None:
    pages, ds = _doc(_fees)
    table = ds.tables[ds.info(*_find(pages, "Swiss securities")).table]
    by_label = {r.cells.get(0, ""): (k, r) for k, r in enumerate(table.rows)}
    group_k, group = by_label["Custody of securities"]
    assert group.kind == "group"
    for child in ("Swiss securities", "Foreign securities", "Structured products"):
        assert by_label[child][1].parent == group_k
    total = by_label["Total custody"][1]
    assert total.kind == "total" and total.parent == group_k
    assert by_label["Account keeping"][1].parent is None


def test_table_running_onto_next_page_keeps_its_columns() -> None:
    pages, ds = _doc(_fees, _carry_on)
    first = ds.tables[ds.info(*_find(pages, "Bonds")).table]
    second = ds.tables[ds.info(*_find(pages, "Funds")).table]
    assert first.continues == second.id
    page, line = _find(pages, "Funds")
    assert ds.column_header(page, line, 1) == first.columns[1].header


def test_prose_in_two_page_columns_is_not_a_table() -> None:
    def prose(c: canvas.Canvas) -> None:
        c.setFont("Helvetica", 10)
        left = [
            "The bank keeps securities in",
            "safe custody for its clients and",
            "reports on them every quarter.",
        ]
        right = [
            "Clients may ask for a copy of",
            "every statement at any time and",
            "without charge from the branch.",
        ]
        for k, (a, b) in enumerate(zip(left, right, strict=True)):
            c.drawString(50, 700 - 14 * k, a)
            c.drawString(320, 700 - 14 * k, b)

    _pages, ds = _doc(prose)
    assert ds.tables == []
