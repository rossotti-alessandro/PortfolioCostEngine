"""Purchase lots, long lists and codes on American and British statements (SC-5.90). SYNTHETIC pages."""

from decimal import Decimal as D

from pce.extraction import columns, lots
from pce.extraction.holdings import is_cusip, read_page
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import _add_titled_holdings

Row = list[tuple[float, str]]
TITLES: Row = [
    (40, "DESCRIPTION"),
    (300, "QUANTITY"),
    (380, "UNIT COST"),
    (460, "COST BASIS"),
    (540, "MARKET PRICE"),
    (620, "MARKET VALUE"),
]


def _page(*rows: Row, number: int = 1) -> PageInfo:
    """Names start at their x, figures (x from 200) end there."""
    lines = []
    for i, cells in enumerate(rows):
        y = 50.0 + 12 * i
        boxes = [
            Cell(t, (x, y, x + 5.0 * len(t), y + 8) if x < 200 else (x - 5.0 * len(t), y, x, y + 8))
            for x, t in cells
        ]
        lines.append(Line(number, boxes, "pdfplumber-text"))
    return PageInfo(number, 792, 612, "pdfplumber-text", lines)


def _lot(opens: str, quantity: str, cost: str, value: str) -> Row:
    return [(40, opens), (300, quantity), (380, "10.00"), (460, cost), (620, value)]


NAME: list[Row] = [[(40, "ALPHA FUNDS INC")], [(40, "GROWTH FUND CL I")], [(40, "ALPHX")]]
LOTS = [
    _lot("Acquired 03/21/19", "100.00000", "1,000.00", "1,200.00"),
    _lot("Acquired 04/15/19", "50.00000", "500.00", "600.00"),
    _lot("Reinvestments", "2.50000", "25.00", "30.00"),
]
TOTAL: Row = [(40, "Total"), (300, "152.50000"), (460, "$1,525.00"), (540, "12.0000"), (620, "$1,830.00")]
ALPHA = ("ALPHA FUNDS INC GROWTH FUND CL I", "ALPHX", D("152.50000"), D("12.0000"), D("1830.00"))


def _held(*pages: PageInfo) -> list[tuple]:
    return [(h.name, h.code, h.quantity, h.price, h.value) for p in lots.whole(pages) for h in read_page(p)]


def test_the_holding_is_the_total_of_its_lots() -> None:
    page = _page(TITLES, *NAME, *LOTS, TOTAL)
    assert _held(page) == [ALPHA]
    assert len(lots.whole([page])[0].lines) == len(page.lines)
    assert page.lines[4].text.startswith("Acquired")  # the page as printed stays as it is


def test_lots_that_go_on_over_the_page_count_once() -> None:
    first = _page(TITLES, *NAME, *LOTS[:2], [(40, "SYNTHETIC Statement footer")])
    second = _page(TITLES, LOTS[2], TOTAL, number=2)
    ((name, *figures),) = _held(first, second)
    assert name.startswith("ALPHA FUNDS INC GROWTH FUND CL I")
    assert figures == list(ALPHA[1:])


def test_the_first_lot_may_stand_beside_the_name() -> None:
    first = _lot("ALPHA FUNDS INC", "100.00000", "1,000.00", "1,200.00")
    page = _page(TITLES, first, [(40, "GROWTH FUND CL I")], [(40, "ALPHX")], *LOTS[1:], TOTAL)
    assert _held(page) == [ALPHA]


def test_dated_lots_take_their_price_from_the_lots_and_their_code_from_the_label() -> None:
    name: Row = [(40, "BETA VALUE ETF"), (500, "Security Identifier: BETV")]
    code: Row = [(40, "Dividend Option: Cash"), (500, "CUSIP: 037833100")]
    a: Row = [(40, "12/20/22"), (300, "70.0000"), (460, "700.00"), (540, "11.0000"), (620, "770.00")]
    b: Row = [(40, "01/20/23"), (300, "30.0000"), (460, "330.00"), (540, "11.0000"), (620, "330.00")]
    covered: Row = [(40, "Total Covered"), (300, "100.0000"), (460, "1,030.00"), (620, "1,100.00")]
    total: Row = [(40, "Total"), (300, "100.0000"), (460, "$1,030.00"), (620, "$1,100.00")]
    want = ("BETA VALUE ETF", "037833100", D("100.0000"), D("11.0000"), D("1100.00"))
    assert _held(_page(TITLES, name, code, a, b, covered, total)) == [want]


def test_a_total_that_the_lots_do_not_reach_changes_nothing() -> None:
    wrong: Row = [
        (40, "Total"),
        (300, "999.00000"),
        (460, "$9,999.00"),
        (540, "12.0000"),
        (620, "$11,988.00"),
    ]
    page = _page(TITLES, *NAME, *LOTS, wrong)
    assert [ln.text for ln in lots.whole([page])[0].lines[4:]] == [ln.text for ln in page.lines[4:]]


def test_the_total_of_different_products_is_no_holding() -> None:
    a = _lot("ALPHA INC", "100.00", "1,000.00", "1,200.00")
    b = _lot("BETA INC", "50.00", "500.00", "600.00")
    total: Row = [(40, "Total"), (300, "150.00"), (460, "1,500.00"), (620, "1,800.00")]
    page = _page(TITLES, a, b, total)
    assert lots.whole([page])[0].lines == page.lines


LIST: Row = [(40, "Description"), (400, "Market value"), (500, "Share")]


def _list(n: int, total: str | None, first: int = 0) -> list[Row]:
    rows: list[Row] = [
        [(40, f"Company {chr(65 + i)} Ord"), (400, f"{1000 + i}.50"), (500, f"{i}.25%")]
        for i in range(first, n)
    ]
    return [*rows, *([[(40, "Grand Total"), (400, total), (500, "100%")]] if total else [])]


def _roles(monkeypatch) -> None:
    """The columns as the model names them: names first, then the value."""

    def named(page: PageInfo) -> list[columns.Column]:
        found = columns.find_columns(page)
        return [
            c.model_copy(update={"role": {0: "name", 1: "value"}.get(i, "ignore")})
            for i, c in enumerate(found)
        ]

    monkeypatch.setattr(columns, "guess_columns", named)


def test_a_long_list_is_proven_by_its_total_over_two_pages(monkeypatch) -> None:
    _roles(monkeypatch)
    total = sum((D(f"{1000 + i}.50") for i in range(20)), D(0))
    pages = [_page(LIST, *_list(12, None)), _page(*_list(20, f"{total:,}", first=12), number=2)]
    got = columns.listed(pages)
    assert [len(got[i]) for i in (0, 1)] == [12, 8]
    assert {h.proof for rows in got.values() for h in rows} == {"list"}


def test_a_list_off_its_total_or_a_short_one_is_not_proven(monkeypatch) -> None:
    _roles(monkeypatch)
    assert columns.listed([_page(LIST, *_list(20, "20,201.00"))]) == {}
    short = sum((D(f"{1000 + i}.50") for i in range(6)), D(0))
    assert columns.listed([_page(LIST, *_list(6, f"{short:,}"))]) == {}


def test_a_code_on_a_line_of_its_own() -> None:
    assert is_cusip("037833100")
    assert not is_cusip("037833101") and not is_cusip("ABCDEFGHI")
    row: Row = [(40, "GAMMA CITY"), (300, "1,000.00"), (540, "101.00"), (620, "1,010.00")]
    page = _page(TITLES, row, [(40, "HSG DUE 07/01/30"), (460, "999.00")], [(40, "CUSIP: 037833100")])
    assert [(h.name, h.code) for h in read_page(page)] == [("GAMMA CITY", "037833100")]


def test_a_holding_listed_again_without_its_price_counts_once() -> None:
    row: Row = [(40, "GAMMA CITY HOUSING"), (300, "1,000.00"), (540, "101.00"), (620, "1,010.00")]
    first = _page(TITLES, row, [(40, "CUSIP: 037833100")])
    titles: Row = [(40, "DESCRIPTION"), (200, "SYMBOL / CUSIP"), (300, "QUANTITY"), (620, "MARKET VALUE")]
    again: Row = [(40, "GAMMA CITY"), (200, "037833100"), (300, "1,000.00"), (620, "1,010.00")]
    other: Row = [(40, "CASH"), (620, "50.00")]
    total: Row = [(40, "Total"), (620, "1,060.00")]
    second = _page(titles, again, other, total, number=2)
    prof = DocumentProfile(doc_type=DocType.PORTFOLIO_STATEMENT, type_score=1.0)
    facts = _add_titled_holdings([first, second], prof, [])
    assert [f.value for f in facts if f.value == "1010.00"] == ["1010.00"]


def test_a_statement_without_a_currency_gives_none() -> None:
    row: Row = [(40, "GAMMA CITY HOUSING"), (300, "1,000.00"), (540, "101.00"), (620, "1,010.00")]
    (fact,) = _add_titled_holdings(
        [_page(TITLES, row)], DocumentProfile(doc_type=DocType.PORTFOLIO_STATEMENT, type_score=1.0), []
    )
    assert fact.currency is None
