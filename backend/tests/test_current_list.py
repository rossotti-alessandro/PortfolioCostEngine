"""Only what the client holds today counts, under its full name (SC-5.100). Every page is SYNTHETIC."""

from io import BytesIO
from types import SimpleNamespace

from pdfminer.psparser import PSSyntaxError
from reportlab.pdfgen import canvas

from pce.extraction import layout
from pce.extraction.columns import Column, _latest_value
from pce.extraction.parsers import _listed_at, extract

Line = str | list[tuple[int, str]]


def _pdf(*pages: list[Line]) -> bytes:
    """One page per list: a text is a line of its own, a list a row of (x, text). Figures end at x."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(842, 595))
    for lines in pages:
        pdf.setFont("Helvetica", 8)
        y = 560
        for line in lines:
            for x, text in [(40, line)] if isinstance(line, str) else line:
                figure = text[:1].isdigit() or text[:1] == "£"
                (pdf.drawRightString if figure else pdf.drawString)(x, y, text)
            y -= 14
        pdf.drawString(40, 20, "SYNTHETIC")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _held(data: bytes) -> dict[str, str]:
    """Every holding shown, counted or waiting for a person."""
    result, _ = extract("synthetic.pdf", data)
    return {f.label: f.value for f in result.facts if f.kind == "position"}


def _quarter(day: str, rows: list[tuple[str, str, str, str]]) -> list[Line]:
    titles = [(40, "Description"), (300, "Quantity"), (400, "Price"), (500, "Market Value")]
    return [
        "Portfolio Holdings",
        day,
        titles,
        *([(40, n), (330, q), (430, p), (550, v)] for n, q, p, v in rows),
    ]


def test_the_lists_of_earlier_quarters_are_neither_counted_nor_proposed():
    june = [
        ("Alpine Core Equity", "100", "40.00", "4,000"),
        ("Lakeside Bond", "200", "50.00", "10,000"),
        ("Harbor Energy", "300", "20.00", "6,000"),
    ]
    september = [
        ("Alpine Core Equity", "100", "45.00", "4,500"),
        ("Lakeside Bond", "210", "52.00", "10,920"),
        ("Summit Health", "30", "101.00", "3,030"),
    ]
    held = _held(_pdf(_quarter("June 30, 2025", june), _quarter("September 30, 2025", september)))
    assert held == {"Alpine Core Equity": "4500", "Lakeside Bond": "10920", "Summit Health": "3030"}


def test_the_date_above_a_list_is_read_in_the_ways_reports_print_it():
    for text in ("September 30, 2025", "Investments held at 30th September 2025", "As of 30 September 2025"):
        assert _listed_at(text) == {"2025-09-30"}, text
    assert _listed_at("Payment received on September 30, 2025 from the trustee") == set()


def _first_page() -> list[Line]:
    return [
        "Portfolio statement and accounts as at 31 December 2025",
        [(40, "Quantity"), (110, "Description"), (300, "Date"), (400, "Cost"), (500, "Value")],
        [
            (70, "1,750"),
            (110, "Alpine Gold Notes"),
            (340, "20.05.2016"),
            (430, "14,808.46"),
            (530, "42,991.00"),
        ],
        [(70, "950"), (110, "Lakeside Silver"), (340, "30.04.2024"), (430, "19,161.26"), (530, "26,429.00")],
    ]


def test_a_list_of_trades_with_isins_is_not_a_list_of_holdings():
    titles = [(40, "tipo operazione"), (130, "Data operazione"), (210, "Cod ISIN")]
    titles += [(290, "Den. strumento finanziario"), (440, "Imp valore movimento")]
    trades: list[Line] = [
        [
            (40, "AC"),
            (190, "15/01/2024"),
            (210, "FR001400NC70"),
            (290, "ALPINO 3% 2028"),
            (520, "1.498.860,00"),
        ],
        [
            (40, "AC"),
            (190, "16/01/2024"),
            (210, "DE0001102416"),
            (290, "LAGO 2% 2027"),
            (520, "2.353.512,67"),
        ],
        [
            (40, "VE"),
            (190, "17/01/2024"),
            (210, "FR001400N9V5"),
            (290, "PONTE FRN 2026"),
            (520, "1.000.886,92"),
        ],
    ]
    assert not {"1498860.00", "2353512.67", "1000886.92"} & set(
        _held(_pdf(_first_page(), ["Portafoglio titoli, conflitto di interesse:", titles, *trades])).values()
    )


def test_donations_are_not_holdings():
    def given(name: str, amount: str) -> Line:
        return [(100, "29.11.2024"), (130, f"{name} (donated on 20.06.2024 but reimbursed on"), (530, amount)]

    names = ("Alpine Rescue", "Lakeside City Farm", "Harbor Shelter", "Summit Appeal", "Bridge Trust")
    page: list[Line] = ["SCHEDULE III - CHARITABLE DONATIONS"]
    for i, name in enumerate(names, 1):
        page += [given(name, f"£{i}00.00"), [(181, "29.11.2024)")]]
    held = _held(_pdf(_first_page(), page))
    assert not any("donated" in name for name in held)


def test_lots_under_a_name_are_one_holding_with_the_whole_name():
    page: list[Line] = [
        "Portfolio statement as of December 31, 2025",
        [
            (60, "Quantity"),
            (111, "Description"),
            (320, "Cost"),
            (380, "Total Cost"),
            (460, "Price"),
            (530, "Market Value"),
        ],
        [(99, "ALPINE INCOME"), (250, "ABCFX")],
        [(99, "BUILDER CL F2")],
        [
            (93, "100.0000"),
            (111, "Client investment"),
            (364, "9.500"),
            (430, "950.00"),
            (484, "10.000"),
            (580, "1,000.00"),
        ],
        [
            (93, "20.0000"),
            (111, "Total reinvested"),
            (364, "9.800"),
            (430, "196.00"),
            (484, "10.000"),
            (580, "200.00"),
        ],
        [(93, "120.0000"), (111, "Total quantity"), (430, "1,146.00"), (580, "1,200.00")],
        [(99, "LAKESIDE INDEX ETF"), (250, "LKSD")],
        [
            (93, "30.0000"),
            (111, "Client investment"),
            (364, "40.000"),
            (430, "1,200.00"),
            (484, "50.000"),
            (580, "1,500.00"),
        ],
    ]
    assert _held(_pdf(page)) == {"ALPINE INCOME BUILDER CL F2": "1200.00", "LAKESIDE INDEX ETF": "1500.00"}


def test_the_value_of_this_year_is_taken_beside_the_one_of_last_year():
    def column(title: str, role: str) -> Column:
        return Column(title=title, x0=0, x1=1, role=role)

    cols = _latest_value([column("Value at 31/12/2024", "value"), column("Value at 31/12/2025", "ignore")])
    assert [c.role for c in cols] == ["ignore", "value"]
    cols = _latest_value([column("Value at 31/12/2024", "value"), column("Cost at 31/12/2025", "ignore")])
    assert [c.role for c in cols] == ["value", "ignore"]


def test_a_damaged_note_does_not_stop_the_reading():
    class Damaged(SimpleNamespace):
        @property
        def annots(self):
            raise PSSyntaxError("Invalid dictionary construct")

    assert layout._form_cells(Damaged(page_obj=SimpleNamespace(annots=None))) == []
