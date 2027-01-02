"""Tables that are not the client's list, and long lists with one amount per line (SC-5.101). SYNTHETIC."""

from io import BytesIO

import pytest
from reportlab.pdfgen import canvas

from pce.extraction import proposals
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Fact
from pce.extraction.parsers import extract

Row = str | list[tuple[int, str]]


def _pdf(*pages: list[Row]) -> bytes:
    """One page per list: a text is a line of its own, a list a row of (x, text). Figures end at x."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(595, 842))
    for lines in pages:
        pdf.setFont("Helvetica", 8)
        y = 800
        for line in lines:
            for x, text in [(40, line)] if isinstance(line, str) else line:
                (pdf.drawRightString if text[:1].isdigit() else pdf.drawString)(x, y, text)
            y -= 13
        pdf.drawString(40, 20, "SYNTHETIC")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _held(*pages: list[Row]) -> list[Fact]:
    result, _ = extract("synthetic.pdf", _pdf(*pages))
    return [f for f in result.facts if f.kind == "position"]


def _page(*texts: str) -> PageInfo:
    boxes = [(40.0, 20.0 + 12 * i, 400.0, 30.0 + 12 * i) for i in range(len(texts))]
    lines = [Line(1, [Cell(t, box)], "test") for t, box in zip(texts, boxes, strict=True)]
    return PageInfo(number=1, width=595, height=842, lines=lines, engine="test")


PLACES = ("Alpine", "Lakeside", "Harbor", "Summit", "Bridge", "Valley", "Forest", "Meadow", "Canyon")
FUNDS = [f"{place} {kind}" for place in PLACES for kind in ("Growth Fund II, LP", "Capital Partners")]


def _one_amount_list(total: int) -> list[Row]:
    rows: list[Row] = [
        [(40, name), (340, "Private Equity"), (480, "£"), (560, f"{1_250_117 + 1000 * i:,}")]
        for i, name in enumerate(FUNDS)
    ]
    return [
        "University Endowment: portfolio holdings",
        "Fund Investments as of June 30, 2025 (unaudited)",
        [(500, "Market Value")],
        [(40, "Investment"), (340, "Asset Class"), (530, "6/30/25")],
        *rows,
        [(40, "Total"), (480, "£"), (560, f"{total:,}")],
    ]


SUM = sum(1_250_117 + 1000 * i for i in range(len(FUNDS)))


def test_a_long_list_with_one_amount_on_each_line_is_read_when_it_adds_up(monkeypatch):
    monkeypatch.setattr(proposals, "holds_list", lambda page: True)
    held = _held(_one_amount_list(SUM))
    assert [f.label for f in held] == FUNDS
    assert sum(int(f.value or 0) for f in held) == SUM
    assert not any(f.review and proposals.REASON in f.review.reasons for f in held)  # proven by the total


def test_a_long_list_that_misses_its_total_is_not_counted():
    assert all(f.review for f in _held(_one_amount_list(SUM + 1_000_000)))


def test_trades_not_settled_yet_are_no_holdings_also_on_the_next_page():
    def trade(i: int) -> Row:
        name, amount = f"{FUNDS[i % len(FUNDS)].upper()} {i}", f"{16 + i}.{179 + i}"
        return [(63, name), (314, f"{100 + 7 * i}"), (321, "Alpino Sgr"), (400, "Banca Lago"), (553, amount)]

    total = sum(1000 * (16 + i) + 179 + i for i in range(30))
    first = [
        "Portafoglio titoli: operazioni di acquisto e di vendita di titoli non ancora regolati",
        [
            (63, "Titolo"),
            (280, "Quantità"),
            (323, "Gestore"),
            (400, "Controparte di borsa"),
            (510, "Importo"),
        ],
        *map(trade, range(20)),
    ]
    second = [*map(trade, range(20, 30)), [(63, "Totale"), (553, f"{total:,}".replace(",", "."))]]
    held = [
        "Portafoglio titoli al 31/12/2025, in EUR",
        [(63, "Titolo"), (280, "Quantità"), (400, "Prezzo"), (510, "Controvalore")],
        [(63, "Fondo Alpino Obbligazionario"), (314, "100"), (430, "95,00"), (553, "9.500,00")],
        [(63, "Fondo Lago Azionario"), (314, "210"), (430, "52,00"), (553, "10.920,00")],
    ]
    assert [f.value for f in _held(held, first, second)] == ["9500.00", "10920.00"]


def test_the_model_tells_a_list_of_holdings_from_a_budget():
    assert proposals.holds_list(
        _page(
            "Portfolio holdings as of December 31, 2025",
            "Description Quantity Price Market Value Unrealized Gain",
            *(f"{p} Equity Fund 1,000.00 25.00 25,000.00 1,200.00" for p in PLACES),
        )
    )
    assert not proposals.holds_list(
        _page(
            "Annual budget of the parish: income and expenses, questions and answers for members",
            "Pledges 260,000 250,000",
            "Personnel and payroll taxes 180,000 175,000",
            "Office expenses and insurance 42,000 40,000",
            "Your gifts support our programs; please contact the treasurer with questions.",
        )
    )


def test_a_page_with_hardly_any_words_is_not_judged():
    assert proposals.holds_list(_page("Budget 2025"))


@pytest.mark.parametrize("holds", [True, False])
def test_rows_on_a_page_of_something_else_wait_for_a_person(monkeypatch, holds):
    monkeypatch.setattr(proposals, "holds_list", lambda page: holds)
    held = _held(_one_amount_list(SUM))
    assert len(held) == len(FUNDS)
    assert all(holds is (f.review is None) for f in held)


def test_rows_that_print_quantity_and_price_do_not_wait(monkeypatch):
    monkeypatch.setattr(proposals, "holds_list", lambda page: False)
    held = _held(
        [
            "Portfolio statement as of 31 December 2025, currency EUR",
            [(40, "Description"), (300, "Quantity"), (400, "Price"), (500, "Market Value")],
            [(40, "Alpine Equity Fund"), (340, "100"), (430, "40.00"), (560, "4,000.00")],
            [(40, "Lakeside Bond Fund"), (340, "200"), (430, "50.00"), (560, "10,000.00")],
            [(40, "Total"), (560, "14,000.00")],
        ]
    )
    assert [(f.value, f.review) for f in held] == [("4000.00", None), ("10000.00", None)]
