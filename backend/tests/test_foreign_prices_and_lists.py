"""Prices in another currency, two lists beside each other, account overviews (SC-5.91). SYNTHETIC pages."""

from decimal import Decimal as D

from pce.extraction import columns, lots
from pce.extraction.holdings import printed_rates, read_page
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import _add_titled_holdings

Row = list[tuple[float, str]]


def _page(*rows: Row, number: int = 1, figures: float = 200) -> PageInfo:
    """Text starts at its x, figures (x from ``figures``) end there."""
    lines = []
    for i, cells in enumerate(rows):
        y = 50.0 + 12 * i
        boxes = [
            Cell(t, (x, y, x + 5.0 * len(t), y + 8) if x < figures else (x - 5.0 * len(t), y, x, y + 8))
            for x, t in cells
        ]
        lines.append(Line(number, boxes, "pdfplumber-text"))
    return PageInfo(number, 792, 612, "pdfplumber-text", lines)


FX_TITLES: Row = [(40, "Security"), (300, "Quantity"), (400, "Price"), (500, "Market Value"), (560, "Weight")]
ALPHA: Row = [
    (40, "ALPHA AS"),
    (230, "DKK"),
    (300, "1,000"),
    (400, "872.26"),
    (500, "100,000"),
    (560, "1.2%"),
]


def test_a_printed_rate_proves_a_price_in_another_currency() -> None:
    page = _page(FX_TITLES, ALPHA, [(40, "Total"), (500, "1,100,000.00")])
    rates = printed_rates([page, _page([(40, "Danish Krone"), (300, "8.7226")], number=2)])
    (held,) = read_page(page, (), rates)
    assert (held.value, held.quantity, held.price, held.proof) == (D(100000), D(1000), D("872.26"), "rate")
    other = printed_rates([_page([(40, "Danish Krone"), (300, "8.7326")], number=2)])
    assert read_page(page) == [] and read_page(page, (), other) == []


def test_titles_over_three_lines_name_the_three_lines_of_a_holding() -> None:
    page = _page(
        FX_TITLES,
        [(400, "Forex Rate"), (500, "Accruals")],
        [(400, "Yield"), (500, "Estimated Income")],
        [(40, "ALPHA KK"), (230, "JPY"), (300, "31,270"), (400, "4,382.00"), (500, "897,760"), (560, "1.5%")],
        [(40, "Shs"), (400, "152.63")],
        [(40, "6911485"), (400, "0.73%"), (500, "6,556")],
    )
    assert [(h.name, h.price, h.value) for h in read_page(page)] == [("ALPHA KK", D("4382.00"), D(897760))]


def test_a_quantity_may_stand_before_the_name_under_its_title() -> None:
    titles: Row = [(90, "Holding"), (330, "Book Cost"), (400, "Price"), (500, "Value as at"), (560, "Yield")]
    rows: list[Row] = [
        [(40, f"{n},000.00 {name}"), (330, "9,999"), (400, price), (500, value), (560, "4.8")]
        for n, name, price, value in (
            ("100", "TOTAL SA 7.0000%", "147.38", "147,377"),
            ("250", "BETA PLC 1.1250%", "99.96", "249,893"),
            ("150", "GAMMA PLC 5.3400%", "118.52", "177,780"),
        )
    ]
    for i, row in enumerate(rows):  # one cell on the page, a word each for the reader
        row[0] = (40, row[0][1].split(" ", 1)[0])
        row.insert(1, (100, ["TOTAL SA", "BETA PLC", "GAMMA PLC"][i]))
    accrued: Row = [(100, "+ Accrued Interest"), (330, "154"), (500, "0")]
    page = _page(titles, rows[0], accrued, rows[1], accrued, rows[2], accrued)
    assert [(h.name, h.quantity, h.value) for h in read_page(page)] == [
        ("TOTAL SA", D(100000), D(147377)),
        ("BETA PLC", D(250000), D(249893)),
        ("GAMMA PLC", D(150000), D(177780)),
    ]


def test_an_overview_of_accounts_holds_nothing() -> None:
    page = _page(
        [(40, "Name"), (150, "Account Number"), (400, "Change in Value"), (500, "Ending Value")],
        [(40, "ALPHA FOUNDATION"), (150, "316-01"), (400, "21,086"), (500, "2,778,848")],
        [(40, "ALPHA TRUST"), (150, "316-02"), (400, "(38,858)"), (500, "7,129,547")],
        [(40, "Total Accounts"), (400, "(17,772)"), (500, "9,908,395")],
    )
    assert read_page(page) == []


def test_the_cash_at_each_bank_under_its_sum() -> None:
    titles: Row = [(40, "Description"), (400, "Market Value"), (500, "Est Ann Income")]
    first: Row = [(40, "ALPHA BANK N.A. #"), (400, "$555,007.37"), (500, "$56.00")]
    second: Row = [(40, "BETA BANK NA #"), (400, "245,000.33"), (500, "25.00")]
    total: Row = [(40, "BANK DEPOSITS"), (400, "$800,007.70"), (500, "$81.00")]
    got = read_page(_page(titles, first, second, total))
    assert [(h.name, h.value, h.proof) for h in got] == [
        ("ALPHA BANK N.A.", D("555007.37"), "cash"),
        ("BETA BANK NA", D("245000.33"), "cash"),
    ]
    assert read_page(_page(titles, first, total)) == []


def test_purchases_and_reinvestments_are_lots_of_one_holding() -> None:
    def lot(name: str, day: str, quantity: str, price: str, cost: str, value: str) -> Row:
        cells = [(40, name), (200, day), (300, quantity), (380, price), (460, cost), (560, value)]
        return [(x, t) for x, t in cells if t]

    page = _page(
        [
            (40, "Security Description"),
            (200, "Trade Date"),
            (300, "Quantity"),
            (380, "Share Price"),
            (460, "Total Cost"),
            (560, "Market Value"),
            (680, "Unrealized Gain/(Loss)"),
        ],
        lot("ALPHA FUND A (ALPHX)", "3/10/16", "100.000", "$10.000", "$900.00", "$1,000.00"),
        lot("", "4/11/16", "50.000", "10.000", "450.00", "500.00"),
        lot("", "Purchases", "150.000", "", "1,350.00", "1,500.00"),
        lot("Short Term Reinvestments", "", "5.000", "", "45.00", "50.00"),
        lot("", "Total", "155.000", "", "1,395.00", "1,550.00"),
        lot("BETA FUND A (BETAX)", "3/10/16", "10.000", "20.000", "150.00", "200.00"),
        figures=250,
    )
    (whole,) = lots.whole([page])
    assert [(h.name, h.quantity, h.price, h.value) for h in read_page(whole)] == [
        ("ALPHA FUND A (ALPHX)", D("155.000"), D("10.000"), D("1550.00")),
        ("BETA FUND A (BETAX)", D("10.000"), D("20.000"), D("200.00")),
    ]


ISINS = ["US0378331005", "CH0038863350", "DE0007164600", "FR0000120271", "GB0002634946", "CH0012032048"]
ISINS += ["CH0012005267", "US5949181045", "US0231351067", "NL0000235190"]


def _two_lists(total: str) -> PageInfo:
    """Ten products on the left and ten on the right, the right columns a little further apart; the total of
    all stands beside the last row, without a name."""
    rows: list[Row] = []
    for i, isin in enumerate(ISINS):
        left: Row = [(40, f"Left {chr(65 + i)} plc"), (120, isin), (270, f"{1000 + i}.50"), (310, f"{i}.10%")]
        right: Row = [(330, f"Right {chr(65 + i)} plc"), (395, isin), (580, f"{2000 + i}.50")]
        rows.append([*left, *right, (630, f"{i}.20%")])
    rows[-1][4:] = [(580, total), (630, "100.00%")]
    return _page([(40, "Portfolio as at 31 July 2024")], [(40, "Holding"), (270, "Market value")], *rows)


def _boxes(page: PageInfo) -> PageInfo:
    """Names and codes of the right list start at their x too."""
    for ln in page.lines:
        for c in ln.cells:
            x0, y0, x1, y1 = c.bbox
            if x0 > 200 and not c.text[:1].isdigit():
                c.bbox = (x1, y0, x1 + x1 - x0, y1)
    return page


def test_two_lists_beside_each_other_are_read_and_their_total_is_no_value(monkeypatch) -> None:
    def named(page: PageInfo) -> list[columns.Column]:
        roles = {0: "name", 1: "code", 2: "value"}
        return [
            c.model_copy(update={"role": roles.get(i, "ignore")})
            for i, c in enumerate(columns.find_columns(page))
        ]

    monkeypatch.setattr(columns, "guess_columns", named)
    total = sum((D(f"{1000 + i}.50") for i in range(10)), D(0))
    total += sum((D(f"{2000 + i}.50") for i in range(9)), D(0))
    page = _boxes(_two_lists(f"{total:,}"))
    assert columns.side_by_side(page) is not None
    assert {i: len(rows) for i, rows in columns.listed([page]).items()} == {0: 19}
    profile = DocumentProfile(doc_type=DocType.PORTFOLIO_STATEMENT, type_score=1.0)
    values = [D(f.value) for f in _add_titled_holdings([page], profile, [])]
    assert len(values) == 19 and sum(values) == total
