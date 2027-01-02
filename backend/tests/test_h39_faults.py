"""Faults the blind test h39 showed (SC-5.107): signatures, scans with blank text, amortised cost beside the
market value, group totals, receivables and lists with gains after the value. SYNTHETIC."""

import io
from decimal import Decimal as D

import pytest
from PIL import Image
from reportlab.pdfgen import canvas

from pce.extraction import columns, holdings, layout, ledger, turned
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[list[tuple[float, str]]], number: int = 1) -> PageInfo:
    """Cells as (edge, text): the left edge up to 200, the right edge after it."""
    lines = []
    for n, row in enumerate(rows):
        y = 40 + 12 * n
        cells = [
            Cell(t, (x, y, x + 4 * len(t), y + 8) if x < 200 else (x - 4 * len(t), y, x, y + 8))
            for x, t in row
        ]
        lines.append(Line(number, cells, "test"))
    return PageInfo(number, 800, 842, "test", lines)


NAMES = ("ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON", "ZETA")


def _signed_pdf() -> bytes:
    """A filled field beside a signature whose references lead back to itself."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.drawString(60, 700, "SYNTHETIC fee")
    c.acroForm.textfield(name="fee", value="1.25 %", x=300, y=695, width=80, height=16)
    c.acroForm.textfield(name="sign", value="SIGN", x=300, y=600, width=80, height=16)
    c.save()
    data = buf.getvalue()
    at = data.index(b"(SIGN)")
    start, end = data.rindex(b" obj", 0, at), data.index(b"endobj", at)
    number = data[:start].split()[-2]
    sign = (
        b"<< /Type /Annot /Subtype /Widget /FT /Sig /Rect [300 600 380 616] /V << /Loop %s 0 R >> >>" % number
    )
    size = end - start - 5
    assert len(sign) < size
    return data[: start + 5] + sign.ljust(size - 1) + b"\n" + data[end:]


def test_a_signature_that_points_to_itself_does_not_stop_the_reader() -> None:
    page = layout.read_pdf(_signed_pdf())[0]
    assert [c.text for line in page.lines for c in line.cells] == ["SYNTHETIC fee", "1.25 %"]


def test_a_text_layer_of_blanks_does_not_hide_a_scan(monkeypatch: pytest.MonkeyPatch) -> None:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.drawInlineImage(Image.new("RGB", (60, 80), "white"), 0, 0, 595, 842)
    for n in range(20):
        c.drawString(40, 800 - 12 * n, " " * 60)
    c.save()
    monkeypatch.setattr(turned, "_scan_turn", lambda page: 90)
    pdf = layout.open_pdfium(buf.getvalue())
    assert turned._turn(pdf[0]) == 90


def _amortised(titles: tuple[str, str]) -> PageInfo:
    rows = [[(40, "SYNTHETIC portfolio, 31 December 2025")]]
    rows.append([(40, "Description"), (330, "Par"), (400, "Market"), (500, titles[0]), (600, titles[1])])
    for i, name in enumerate(NAMES):
        par, price = D(1000 * (i + 3)), D("1.0125") + D(i) / 1000
        figures = (f"{par:,.2f}", f"{price:.4f}", f"{par * D('0.99'):,.2f}", f"{par * price:,.2f}")
        rows.append([(40, f"{name} SYNTHETIC BOND"), *zip((330, 400, 500, 600), figures, strict=True)])
    return _page(rows)


@pytest.mark.parametrize("titles", [("Amort Cost", "Market Val"), ("Book", "Value")])
def test_units_times_price_name_the_market_value(titles: tuple[str, str]) -> None:
    cols = columns.guess_columns(_amortised(titles))
    assert [c.role for c in cols] == ["name", "quantity", "price", "ignore", "value"]


def test_names_under_the_title_shares_are_no_quantity() -> None:
    cols = columns.guess_columns(_amortised(("Amort Cost", "Market Val")))
    cols[0].title, cols[0].role = "Shares", "quantity"
    cols[1].role = "ignore"
    assert columns._own_names(_amortised(("Amort Cost", "Market Val")), cols)[0].role == "name"


@pytest.mark.parametrize(
    ("name", "total"),
    [("FHLMC Pass-Thru Total Total Count 5", True), ("SYNTHETIC Total Return Fund 5", False)],
)
def test_a_group_total_with_a_count(name: str, total: bool) -> None:
    assert bool(holdings._TOTAL.search(name)) is total


@pytest.mark.parametrize(
    ("name", "owed"),
    [
        ("Dividend receivable", True),
        ("Receivable for investments sold", True),
        ("Accounts payable", True),
        ("SYNTHETIC Trade Receivables Fund", False),
    ],
)
def test_what_is_owed_is_no_holding(name: str, owed: bool) -> None:
    assert bool(columns.OWED.match(name)) is owed


def _with_gains(again: bool) -> PageInfo:
    """Private funds: quantity, cost, value, then the gain of the year; the sum perhaps once more."""
    rows: list[list[tuple[float, str]]] = [[(40, "SYNTHETIC TRUST, schedule of investments")]]
    for i, name in enumerate((*NAMES, *NAMES)):
        n, gain = (i + 2, f"{i}.00") if i < len(NAMES) else (0, "(15.00)")
        rows.append([(40, f"{name} SYNTHETIC PARTNERS {i}"), (300, "100"), (400, "1,000.00")])
        if n:
            rows.append([(40, "01/02/25 sale"), (300, f"({n})"), (400, f"({n}0.00)")])
        cost, value = f"{1000 - 10 * n:,}.00", f"{2000 - 20 * n:,}.00"
        rows.append([(300, f"{100 - n}"), (400, cost), (500, value), (600, gain)])
    rows.append([(400, "11,730.00"), (500, "23,460.00"), (600, "(75.00)")])
    if again:
        rows.append([(40, "As at 31 August 2025"), (300, "1,173.00"), (500, "23,460.00")])
    return _page(rows)


@pytest.mark.parametrize("again", [False, True])
def test_the_value_before_the_gain_is_taken_and_its_sum_is_no_holding(again: bool) -> None:
    accounts = ledger.read([_with_gains(again)])
    assert accounts.proven
    left = [98 - i for i in range(len(NAMES))] + [100] * len(NAMES)
    assert [(h.quantity, h.value) for h in accounts.rows[0]] == [(D(n), D(20 * n)) for n in left]
