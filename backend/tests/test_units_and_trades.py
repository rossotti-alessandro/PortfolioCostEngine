"""General remedies after the blind test h38 (SC-5.105): amounts in thousands, trades, market beside book
value, sector subtotals and values proven by their shares. SYNTHETIC."""

from decimal import Decimal

import pytest

from pce.extraction import columns, holdings, units
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact, Review

FIGURES = ("Quantity", "Value", "Cost Basis")  # titles that end where their figures do


def _page(rows: list[list[tuple[float, str]]], number: int = 1) -> PageInfo:
    """Cells as (left edge, text); a figure ends 60 points right of it."""
    lines = []
    for n, row in enumerate(rows):
        top = 40 + 12 * n
        cells = [
            Cell(t, (x + 60 - 5 * len(t), top, x + 60, top + 8))
            if t[:1].isdigit() or t[:1] == "$" or t in FIGURES
            else Cell(t, (x, top, x + 5 * len(t), top + 8))
            for x, t in row
        ]
        lines.append(Line(number, cells, "test"))
    return PageInfo(number, 700, 842, "test", lines)


@pytest.mark.parametrize(
    ("text", "unit"),
    [
        ("Importi in euro migliaia", 1000),
        ("£'000", 1000),
        ("(in thousands of euros)", 1000),
        ("Beträge in CHF 1'000", 1000),
        ("Valori in milioni di euro", 1_000_000),
        ("CHF 1'000", None),
        ("Thousands", None),
        ("we hold 3 thousand clients in euro", None),
    ],
)
def test_a_line_that_states_the_unit(text: str, unit: int | None) -> None:
    assert units.stated(text) == unit


def _fact(page: PageInfo, line: int, value: str, reasons: list[str] | None = None, **extra: str) -> Fact:
    fact = Fact(
        key=f"position:name:{line}",
        kind="position",
        field="market_value",
        label="SYNTHETIC",
        value=value,
        extra=dict(extra),
        evidence=Evidence(page=page.number, bbox=page.lines[line].bbox, snippet="", engine="test"),
    )
    if reasons:
        fact.review = Review(status="needs_review", reasons=reasons)
    return fact


def _listed(unit: str) -> PageInfo:
    rows = [[(40, f"SYNTHETIC {c}"), (300, f"{i + 4}.945")] for i, c in enumerate("ABC")]
    return _page([[(40, unit)], [(40, "Titolo"), (300, "Valore di mercato")], *rows])


def test_holdings_in_thousands_are_multiplied_with_the_currency_of_the_unit() -> None:
    page = _listed("Importi in euro migliaia")
    facts = [_fact(page, 2, "4945", ["currency_unclear"]), _fact(page, 3, "5945")]
    units.apply([page], facts)
    assert [Decimal(f.value or 0) for f in facts] == [4_945_000, 5_945_000]
    assert facts[0].currency == "EUR" and facts[0].review is None
    assert facts[0].extra["unit"] == "1000"


@pytest.mark.parametrize(
    ("values", "extra"),
    [
        (["4945.10", "5945"], {}),  # cents
        (["4945000", "5945000"], {}),  # too large for thousands
        (["5000", "5000"], {"quantity": "100", "price": "50"}),  # the figures multiply out as printed
    ],
)
def test_a_list_in_full_amounts_under_the_unit_of_a_chart_stays(values: list[str], extra: dict) -> None:
    page = _listed("£ 000s")
    facts = [_fact(page, i + 2, v, **extra) for i, v in enumerate(values)]
    units.apply([page], facts)
    assert [f.value for f in facts] == values


def test_rows_that_say_purchase_or_sale_are_trades() -> None:
    def row(kind: str, i: int) -> list[tuple[float, str]]:
        return [
            (40, kind),
            (160, f"SYNTHETIC {i} INC"),
            (300, f"{i + 3}00"),
            (380, "$10.00"),
            (460, f"${i + 3},000.00"),
        ]

    titles = [(40, "Description"), (160, "Stock"), (300, "Quantity"), (380, "Price"), (460, "Value")]
    page = _page(
        [titles, *(row(k, i) for i, k in enumerate(["Security Sale", "Security Purchase", "Sell", "Sold"]))]
    )
    assert columns.moves_from(page) == 0
    held = _page([titles, *(row(k, i) for i, k in enumerate(["Equity", "Equity", "Sale", "Bond"]))])
    assert columns.moves_from(held) == len(held.lines)


def test_subtotals_named_after_their_sector_prove_the_rows_above() -> None:
    page = _page(
        [
            [(40, "Sector"), (160, "Ticker"), (260, "Quantity"), (360, "Value"), (460, "Cost Basis")],
            [(40, "Energy"), (160, "AAB"), (260, "333"), (360, "$46,167"), (460, "$45,055")],
            [(160, "AAC"), (260, "760"), (360, "$61,925"), (460, "$63,148")],
            [(40, "Energy Total"), (260, "1,093"), (360, "$108,092"), (460, "$108,203")],
            [(40, "Technology"), (160, "AAD"), (260, "505"), (360, "$32,345"), (460, "$40,498")],
            [(160, "V"), (260, "210"), (360, "$73,469"), (460, "$51,751")],
            [(160, "AAF"), (260, "620"), (360, "$19,629"), (460, "$18,749")],
            [(40, "Technology Total"), (260, "1,335"), (360, "$125,443"), (460, "$110,998")],
            [(40, "Grand Total"), (260, "2,428"), (360, "$233,535"), (460, "$219,201")],
        ]
    )
    assert [r.code for r in holdings.read_page(page)] == ["AAB", "AAC", "AAD", "V", "AAF"]


def test_market_values_replace_book_values_proven_by_their_total() -> None:
    figures = [
        ("1.023.945", "1.024.965"),
        ("1.027.239", "1.027.665"),
        ("1.013.539", "1.014.448"),
        ("1.041.440", "1.040.048"),
    ]
    rows = [
        [(40, f"SYNTHETIC {c} SPA"), (260, a), (380, b)] for c, (a, b) in zip("ABCD", figures, strict=True)
    ]
    page = _page(
        [
            [(40, "Titolo"), (260, "Valore di libro"), (380, "Valore di mercato")],
            *rows,
            [(40, "TOTALE"), (260, "4.106.163"), (380, "4.107.126")],
        ]
    )
    booked = [
        holdings.Holding(r[0][1], Decimal(r[1][1].replace(".", "")), i + 1, "list")
        for i, r in enumerate(rows)
    ]
    assert [r.value for r in columns._at_market(page, booked)] == [1_024_965, 1_027_665, 1_014_448, 1_040_048]


ISINS = (
    "DE000BU0E329",
    "NL0015002N80",
    "US3696043013",
    "US5324571083",
    "US11135F1012",
    "DE0001102465",
    "IT0005358806",
)


@pytest.mark.parametrize("proven", [True, False])
def test_values_that_are_the_printed_shares_of_one_total_need_no_title(proven: bool) -> None:
    values = [501_035, 317_714, 133_212, 114_285, 110_825, 103_506, 99_176]
    shares = [v / 45_530 if proven else 3.0 + i for i, v in enumerate(values)]
    rows = [
        holdings.Holding(f"SYNTHETIC {i}", Decimal(v), i, "confirmed", isin=isin)
        for i, (v, isin) in enumerate(zip(values, ISINS, strict=True))
    ]
    page = _page(
        [
            [(40, f"SYNTHETIC {i}"), (300, str(v)), (400, f"{s:.2f}%")]
            for i, (v, s) in enumerate(zip(values, shares, strict=True))
        ]
    )
    assert columns._weighted(page, rows) is proven


def test_the_oil_company_is_no_subtotal() -> None:
    assert holdings._TOTAL.match("Energy Total 1,398 $68,852")
    assert not holdings._TOTAL.match("Azioni Total 10.550,00 501.769,75")
    assert not holdings._TOTAL.match("Vanguard Total Bond Fund 1,398")
