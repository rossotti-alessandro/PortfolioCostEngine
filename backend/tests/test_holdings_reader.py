"""Holdings read by their column titles (SC-5.70). Every statement here is SYNTHETIC."""

import io
import re
from collections.abc import Callable
from decimal import Decimal

import pytest
from reportlab.pdfgen import canvas

from pce.demo.generate import Doc
from pce.extraction.holdings import _words, read_page, readings
from pce.extraction.layout import Cell, Line, PageInfo, read_pdf
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import (
    _add_titled_holdings,
    _full_of_holdings,
    _printed_currency,
    _statement_date,
    classify,
    extract,
)
from pce.extraction.vocab import printed_dates


def _cell(text: str, x: float, y: float) -> Cell:
    words = [
        (m.start(), (x + 5.0 * m.start(), y, x + 5.0 * m.end(), y + 8)) for m in re.finditer(r"\S+", text)
    ]
    return Cell(text, (x, y, x + 5.0 * len(text), y + 8), words)


def _page(*rows: list[tuple[float, str]], gap: float = 20.0) -> PageInfo:
    """A page of lines; each cell is (right edge, text), names (left edge, text) when left of 200."""
    lines = []
    for i, cells in enumerate(rows):
        y = 50.0 + gap * i
        lines.append(
            Line(
                1,
                [_cell(t, x if x < 200 else x - 5.0 * len(t), y) for x, t in cells],
                "pdfplumber-text",
            )
        )
    return PageInfo(1, 700, 900, "pdfplumber-text", lines)


def _read(*rows: list[tuple[float, str]], gap: float = 20.0) -> list[tuple]:
    return [(h.name, h.quantity, h.price, h.value) for h in read_page(_page(*rows, gap=gap))]


D = Decimal
CASES = {
    "german, price after value, thousands with an apostrophe": (
        [(40, "Bezeichnung"), (300, "Kurswert"), (400, "Bestand"), (500, "Kurs"), (600, "Einstandskurs")],
        [(40, "Alpha Aktienfonds A"), (300, "12'550.00"), (400, "100"), (500, "125.50"), (600, "110.00")],
        ("Alpha Aktienfonds A", D("100"), D("125.50"), D("12550.00")),
    ),
    "italian, decimal comma, a bond priced per 100": (
        [(40, "Descrizione"), (300, "Quantità"), (400, "Prezzo"), (500, "Controvalore")],
        [(40, "Beta Obbligazione 2030"), (300, "50.000"), (400, "98,40"), (500, "49.200,00")],
        ("Beta Obbligazione 2030", D("50000"), D("98.40"), D("49200.00")),
    ),
    "french, cost column left out": (
        [(40, "Libellé"), (300, "Nombre"), (400, "Prix de revient"), (500, "Cours"), (600, "Valeur")],
        [(40, "Gamma Fonds C"), (300, "200"), (400, "9.00"), (500, "10.50"), (600, "2 100.00")],
        ("Gamma Fonds C", D("200"), D("10.50"), D("2100.00")),
    ),
}


@pytest.mark.parametrize("name", CASES)
def test_columns_are_found_by_their_titles(name: str) -> None:
    titles, row, want = CASES[name]
    assert _read(titles, row) == [want]


TITLES = [(40, "Security"), (300, "Quantity"), (400, "Price"), (500, "Market Value")]


def test_a_row_its_own_figures_do_not_prove_is_no_holding() -> None:
    assert _read(TITLES, [(40, "Alpha Fund"), (300, "100"), (400, "12.00"), (500, "9,999.00")]) == []


def test_purchases_and_sales_are_no_holdings() -> None:
    titles = [(40, "Trade Date"), (120, "Security"), (300, "Quantity"), (400, "Price"), (500, "Total Value")]
    row = [(40, "02/03/2026"), (120, "Alpha Fund"), (300, "100"), (400, "12.00"), (500, "1,200.00")]
    assert _read(titles, row) == []


def test_a_name_wrapped_around_its_figures_is_read_whole() -> None:
    page = _page(
        TITLES,
        [(40, "Alpha Emerging Markets")],
        [(300, "10.00"), (400, "12.00"), (500, "120.00")],
        [(40, "Equity ETF")],
    )
    for line, y in zip(page.lines[1:], (80.0, 84.0, 88.0), strict=True):
        for c in line.cells:
            c.bbox = (c.bbox[0], y, c.bbox[2], y + 8)
    assert [h.name for h in read_page(page)] == ["Alpha Emerging Markets Equity ETF"]


def test_a_purchase_lot_is_part_of_the_holding_above_it() -> None:
    lot = [(40, "ALPHA INC"), (130, "2026-01-05"), (300, "60"), (400, "10.00"), (500, "600.00")]
    whole = [(40, "ALPHA INC"), (300, "100"), (400, "10.00"), (500, "1,000.00")]
    assert _read(TITLES, whole, lot) == [("ALPHA INC", D(100), D("10.00"), D("1000.00"))]


BALANCES = [(40, "Fund Name"), (300, "Balance"), (400, "Assets %")]


def test_a_list_of_balances_is_proven_by_its_shares_and_drops_its_subtotals() -> None:
    page = _page(
        [*BALANCES, (500, "Members")],
        [(40, "Shares"), (300, "$7,000.00"), (400, "70.00%")],
        [(40, "Alpha Fund - ALPHX"), (300, "$4,000.00"), (400, "40.00%"), (500, "12")],
        [(40, "Beta Fund - BETAX"), (300, "$3,000.00"), (400, "30.00%"), (500, "15")],
        [(40, "Gamma Fund - GAMMX"), (300, "$3,000.00"), (400, "30.00%"), (500, "9")],
    )
    assert [(h.code, h.value) for h in read_page(page)] == [
        ("ALPHX", D("4000.00")),
        ("BETAX", D("3000.00")),
        ("GAMMX", D("3000.00")),
    ]


def test_an_allocation_by_asset_class_is_no_list_of_holdings() -> None:
    rows = [
        [(40, n), (300, v), (400, p)]
        for n, v, p in (("Shares", "600.00", "60%"), ("Bonds", "300.00", "30%"), ("Cash", "100.00", "10%"))
    ]
    assert _read([(40, "Asset class"), (300, "Balance"), (400, "Assets %")], *rows) == []


def test_the_figures_name_their_columns_when_the_titles_do_not() -> None:
    rows = [
        [(40, "Alpha Osake"), (300, "120"), (400, "12.35"), (500, "1,482.00"), (600, "4.1")],
        [(40, "Beta Osake"), (300, "75"), (400, "20.10"), (500, "1,507.50"), (600, "4.2")],
        [(40, "Gamma Osake"), (300, "310"), (400, "7.77"), (500, "2,408.70"), (600, "6.7")],
    ]
    want = [
        ("Alpha Osake", D(120), D("12.35"), D("1482.00")),
        ("Beta Osake", D(75), D("20.10"), D("1507.50")),
        ("Gamma Osake", D(310), D("7.77"), D("2408.70")),
    ]
    assert _read(*rows) == want
    assert _read(*rows[:2]) == []  # two rows can agree by chance


def test_cost_and_market_value_without_titles_prove_neither() -> None:
    rows = [
        [
            (40, "Alpha Osake"),
            (250, "120"),
            (330, "10.00"),
            (420, "1,200.00"),
            (500, "12.35"),
            (600, "1,482.00"),
        ],
        [
            (40, "Beta Osake"),
            (250, "75"),
            (330, "18.20"),
            (420, "1,365.00"),
            (500, "20.10"),
            (600, "1,507.50"),
        ],
        [
            (40, "Gamma Osake"),
            (250, "310"),
            (330, "7.10"),
            (420, "2,201.00"),
            (500, "7.77"),
            (600, "2,408.70"),
        ],
    ]
    assert _read(*rows) == []


def test_a_date_in_a_title_and_a_purchase_price_beside_the_price() -> None:
    titles = [(40, "Unternehmen"), (300, "Stück"), (400, "Kaufkurs"), (500, "Kurs"), (620, "(08.06.2026)")]
    above = [(620, "Kurswert")]
    row = [(40, "Alpha AG"), (300, "50"), (400, "96,15"), (500, "112,74"), (620, "5.637,00")]
    page = _page(above, titles, row)
    for c in page.lines[1].cells:
        c.bbox = (c.bbox[0], 60.0, c.bbox[2], 68.0)  # the second line of the same titles
    assert [(h.name, h.price, h.value) for h in read_page(page)] == [("Alpha AG", D("112.74"), D("5637.00"))]


def test_of_two_dated_balances_the_later_one_is_held() -> None:
    titles = [(40, "Investment"), (400, "Balance 1/1/26"), (550, "Balance 3/31/26")]
    rows = [
        [(40, "Alpha Fund"), (400, "1,000.00"), (550, "1,100.00")],
        [(40, "Beta Fund"), (400, "2,000.00"), (550, "2,150.00")],
        [(40, "Total"), (400, "3,000.00"), (550, "3,250.00")],
    ]
    assert [(h.name, h.value) for h in read_page(_page(titles, *rows))] == [
        ("Alpha Fund", D("1100.00")),
        ("Beta Fund", D("2150.00")),
    ]


def test_readings_of_a_printed_number() -> None:
    assert readings("50.000") == [D("50.000"), D("50000")]
    assert readings("(1,234.50)") == [D("-1234.50")]
    assert readings("1.316.426,35") == [D("1316426.35")]
    assert readings("n/a") == []


def _statement(path, rows: Callable[[Doc], None], title: str) -> bytes:
    d = Doc(path, "SYNTHETIC account statement")
    d.header("Synthetic Brokerage LLC", "Boston, MA 02110", "SYNTHETIC account statement", title)
    rows(d)
    d.save()
    return path.read_bytes()


def test_a_statement_of_movements_and_holdings_keeps_both(tmp_path) -> None:
    def rows(d: Doc) -> None:
        d.row([(50, "Holdings as of September 28, 2026", "l")])
        d.row([(50, "Security", "l"), (300, "Units", "r"), (400, "Price", "r"), (500, "Market Value", "r")])
        d.row(
            [
                (50, "Alpha Fund (ALPHX)", "l"),
                (300, "100.00", "r"),
                (400, "$12.00", "r"),
                (500, "$1,200.00", "r"),
            ]
        )
        d.row([(50, "Beta Fund (BETAX)", "l"), (300, "10.00", "r"), (400, "5.00", "r"), (500, "50.00", "r")])

    res, _ = extract("s.pdf", _statement(tmp_path / "s.pdf", rows, "Account activity"))
    held = [(f.label, f.value, f.currency, f.extra.get("code")) for f in res.facts if f.kind == "position"]
    assert res.profile.doc_type == DocType.PORTFOLIO_STATEMENT
    assert res.profile.as_of == "2026-09-28"
    assert held == [
        ("Alpha Fund (ALPHX)", "1200.00", "USD", "ALPHX"),
        ("Beta Fund (BETAX)", "50.00", "USD", "BETAX"),
    ]


def test_american_dates() -> None:
    assert printed_dates("July 01, 2026 to September 30, 2026") == ["2026-07-01", "2026-09-30"]
    assert printed_dates("10/01/2026 - 12/31/2026") == ["2026-10-01", "2026-12-31"]
    assert printed_dates("01/10/2026") == ["2026-10-01"]  # day first unless the text says otherwise


GERMAN = [
    (40, "Gattungsbezeichnung"),
    (300, "Bestand"),
    (400, "Kurs"),
    (500, "Kurswert"),
    (560, "% des Fonds"),
]


def test_the_page_tells_a_decimal_comma_from_a_thousands_mark() -> None:
    """1.352 x 169,050 equals 228.555,60 as 1352 x 169.05 and as 1.352 x 169050 (SC-5.73)."""
    row = [(40, "Alpha Aktien AG"), (300, "1.352"), (400, "169,050"), (500, "228.555,60"), (560, "0,40")]
    other = [(40, "Beta Aktien AG"), (300, "330"), (400, "918,400"), (500, "303.072,00"), (560, "0,52")]
    assert _read(GERMAN, row, other) == [
        ("Alpha Aktien AG", D("1352"), D("169.050"), D("228555.60")),
        ("Beta Aktien AG", D("330"), D("918.400"), D("303072.00")),
    ]


def test_without_a_decimal_mark_the_quantity_stays_empty() -> None:
    titles = [(40, "Titel"), (300, "Bestand"), (400, "Kurs"), (500, "Kurswert")]
    row = [(40, "Alpha Aktien AG"), (300, "1.352"), (400, "169,050"), (500, "228555")]
    assert _read(titles, [*row[:3], (500, "228 555.60")]) == [("Alpha Aktien AG", None, None, D("228555.60"))]


def test_a_face_value_printed_in_thousands() -> None:
    titles = [*GERMAN[:1], (300, "Nominal in 1.000"), *GERMAN[2:]]
    row = [(40, "Alpha Anleihe 2030"), (300, "500"), (400, "97,453"), (500, "487.265,00"), (560, "1,00")]
    other = [(40, "Beta Anleihe 2031"), (300, "80"), (400, "100,871"), (500, "80.696,80"), (560, "0,17")]
    assert _read(titles, row, other) == [
        ("Alpha Anleihe 2030", D("500000"), D("97.453"), D("487265.00")),
        ("Beta Anleihe 2031", D("80000"), D("100.871"), D("80696.80")),
    ]


SHARES = [("Alpha", "10,00", "8.000,00", "8,00"), ("Beta", "20,00", "17.000,00", "17,00")]
SHARES += [("Gamma", "30,00", "25.500,00", "25,50"), ("Delta", "50,00", "42.000,00", "42,00")]


def test_the_printed_share_of_the_total_proves_a_value_in_another_currency() -> None:
    rows = [
        [(40, f"{name} Inc."), (300, "1.000"), (400, price), (500, value), (560, share)]
        for name, price, value, share in SHARES
    ]
    assert _read(GERMAN, *rows) == [
        ("Alpha Inc.", D("1000"), D("10.00"), D("8000.00")),
        ("Beta Inc.", D("1000"), D("20.00"), D("17000.00")),
        ("Gamma Inc.", D("1000"), D("30.00"), D("25500.00")),
        ("Delta Inc.", D("1000"), D("50.00"), D("42000.00")),
    ]
    rows[0][4] = (560, "9,00")  # one share that does not fit leaves too few rows to prove anything
    assert _read(GERMAN, *rows) == []


def test_groups_and_costs_with_a_share_are_no_holdings() -> None:
    group = [(40, "Aktien"), (500, "8.000,00"), (560, "8,00")]
    rows = [[(40, n), (500, v), (560, s)] for n, _, v, s in SHARES]
    assert _read(GERMAN, group, *rows) == []
    assert _read([(40, "Kostenart"), (500, "Betrag"), (560, "Anteil")], *rows) == []


def _currencies(*rows: list[tuple[float, str]]) -> list[tuple]:
    return [(h.name, h.currency, h.proof) for h in read_page(_page(*rows))]


FOREIGN = [(40, "Gattungsbezeichnung"), (300, "Bestand"), (350, ""), (400, "Kurs"), (500, "Kurswert")]


def test_a_price_in_another_currency_is_not_the_currency_of_the_value() -> None:
    """The first currency on the page was taken for every value (SC-5.74)."""
    rows = [
        [(40, f"{name} Inc."), (300, "1.000"), (350, "CAD"), (400, price), (500, value), (560, share)]
        for name, price, value, share in SHARES
    ]
    assert {c for _, c, _ in _currencies(GERMAN, *rows)} == {None}
    in_eur = [*GERMAN[:3], (500, "Kurswert in EUR"), GERMAN[4]]
    assert {c for _, c, _ in _currencies(in_eur, *rows)} == {"EUR"}
    home = [(40, "Epsilon AG"), (300, "500"), (350, "EUR"), (400, "15,00"), (500, "7.500,00"), (560, "7,50")]
    assert {c for _, c, _ in _currencies(GERMAN, *rows, home)} == {"EUR"}


def test_one_exchange_rate_on_three_rows_proves_foreign_prices() -> None:
    figures = [("1.620", "1.615,000", "350.344,14"), ("509", "2.027,000", "138.158,90")]
    figures += [("26.409", "325,250", "1.150.208,53")]
    rows = [
        [(40, f"Fund {i} A/S"), (300, q), (350, "DKK"), (400, p), (500, v)]
        for i, (q, p, v) in enumerate(figures)
    ]
    assert [(h.quantity, h.proof, h.currency) for h in read_page(_page(GERMAN[:4], *rows))] == [
        (D("1620"), "rate", None),
        (D("509"), "rate", None),
        (D("26409"), "rate", None),
    ]
    assert _currencies(GERMAN[:4], *rows[:2]) == []


def test_a_heading_names_the_currency_of_the_rows_below() -> None:
    row = [(300, "100"), (400, "12.00"), (500, "1,200.00")]
    page = [TITLES, [(40, "HKD")], [(40, "Alpha Fund"), *row], [(40, "USD")], [(40, "Beta Fund"), *row]]
    assert _currencies(*page) == [("Alpha Fund", "HKD", "product"), ("Beta Fund", "USD", "product")]


def test_the_subtotal_of_a_group_of_one_is_no_holding() -> None:
    row = [(300, "100"), (400, "12.00"), (500, "1,200.00")]
    assert len(_read(TITLES, [(40, "Alpha Bond"), *row], [(40, "Municipal Bonds"), *row])) == 1
    nothing = [(40, "Dividends"), (300, "0.00"), (500, "0.00")]
    assert _read([(40, "Security"), (300, "Quantity"), (500, "Value")], nothing) == []


def _dated(*titles: str) -> str | None:
    return _statement_date([_page(*([(40, t)] for t in titles))])


def test_the_date_a_statement_is_stated_at() -> None:
    assert _dated("Vermögensaufstellung zum 31.12.2025") == "2025-12-31"
    assert _dated("Composition des actifs au 31.12.25") == "2025-12-31"
    assert _dated("As at 30 June 2023") == "2023-06-30"
    assert _dated("Total 18 holdings as of 02-28-2018") == "2018-02-28"
    assert (
        _dated("Solde initial en date du 1 décembre 2018", "Solde final au 31 décembre 2018") == "2018-12-31"
    )
    assert _dated("Open Positions ( July 01, 2008 - July 31, 2008 )") == "2008-07-31"
    assert _dated("Anleihe rückzahlbar zum 01.07.2099") is None


def test_bonds_in_a_model_portfolio_priced_per_100() -> None:
    """SYNTHETIC: titles broken by a hyphen, the purchase value beside the market value."""
    got = _read(
        [(40, "Anleihe"), (240, "Kauf-"), (300, "Nomi-"), (380, "Kauf-"), (440, "Kurs"), (520, "Depot-")],
        [(240, "wert"), (300, "nale"), (380, "kurs"), (520, "wert")],
        [
            (40, "Alpha Bond"),
            (240, "25.957"),
            (300, "25.000"),
            (380, "103,83"),
            (440, "104,25"),
            (520, "26.063"),
        ],
        [(40, "Beta Bond"), (240, "10.650"), (300, "10.000"), (380, "106,50"), (440, "8,00"), (520, "800")],
        gap=11,
    )
    assert got == [
        ("Alpha Bond", D("25000"), D("104.25"), D("26063")),
        ("Beta Bond", D("10000"), D("8.00"), D("800")),
    ]


def test_the_name_stands_under_its_isin_and_the_value_keeps_its_currency() -> None:
    """SYNTHETIC: the same value twice, dates under the figures, a change that is no value."""
    page = _page(
        [(40, "ISIN"), (300, "Anteile"), (400, "Kurs"), (500, "Kurswert"), (600, "Wertveränderung")],
        [(40, "Name"), (300, "erste Buchung"), (400, "Kursdatum"), (600, "TWR")],
        [
            (40, "IE00B4L5Y983"),
            (300, "18,2299"),
            (400, "179,2800 EUR"),
            (500, "3.268,26 EUR"),
            (600, "-6,71"),
        ],
        [(40, "Alpha Multi Flex"), (300, "02.07.2008"), (400, "30.09.2023"), (600, "-0,20%")],
        [(40, "CH0012005267"), (300, "10,8345"), (400, "32,3300 USD"), (500, "350,28 USD"), (600, "2,27")],
        [(40, "Beta Value Fund"), (300, "25.08.2022"), (400, "30.09.2023"), (600, "0,63%")],
        gap=11,
    )
    assert [(h.name, h.isin, h.value, h.currency) for h in read_page(page)] == [
        ("Alpha Multi Flex", "IE00B4L5Y983", D("3268.26"), "EUR"),
        ("Beta Value Fund", "CH0012005267", D("350.28"), "USD"),
    ]


def test_dollar_prices_on_a_canadian_statement() -> None:
    """SYNTHETIC: "105,72 US" is a price in US dollars; the cash balance stands beside the titles."""
    got = _read(
        [
            (40, "Description"),
            (300, "Nombre"),
            (400, "Prix de base"),
            (500, "Cours"),
            (600, "Valeur"),
            (680, "469,69 $"),
        ],
        [(40, "Alpha"), (300, "55"), (400, "5 932,34 $"), (500, "123,67 $"), (600, "6 801,85 $")],
        [(40, "Beta Corp"), (300, "63"), (400, "9 898,81"), (500, "105,72 US"), (600, "9 217,91")],
        [(40, "Gamma Corp"), (300, "76,19964"), (400, "6 097,85"), (500, "102,72 US"), (600, "10 832,88")],
        [(40, "Delta Corp"), (300, "64,05952"), (400, "6 132,08"), (500, "96,07 US"), (600, "8 517,41")],
    )
    assert [(n, v) for n, _, _, v in got] == [
        ("Alpha", D("6801.85")),
        ("Beta Corp", D("9217.91")),
        ("Gamma Corp", D("10832.88")),
        ("Delta Corp", D("8517.41")),
    ]


def test_a_long_report_with_holdings_is_no_price_list(tmp_path) -> None:
    def rows(d: Doc) -> None:
        d.row([(50, "Preisverzeichnis Depotgebühr 0,20 % Ausgabeaufschlag 5,00 %", "l")])
        d.row([(50, "Depot zum 31.12.2025", "l")])
        d.row([(50, "Bezeichnung", "l"), (300, "Stück", "r"), (400, "Kurs", "r"), (500, "Kurswert", "r")])
        for name, q, p, v in (
            ("Alpha AG", "100", "12,50", "1.250,00"),
            ("Beta AG", "200", "15,25", "3.050,00"),
            ("Gamma AG", "300", "20,10", "6.030,00"),
        ):
            d.row([(50, name, "l"), (300, q, "r"), (400, p, "r"), (500, v, "r")])

    res, _ = extract("report.pdf", _statement(tmp_path / "r.pdf", rows, "SYNTHETIC Preisverzeichnis"))
    assert res.profile.doc_type == DocType.PORTFOLIO_STATEMENT
    assert [f.value for f in res.facts if f.kind == "position"] == ["1250.00", "3050.00", "6030.00"]
    assert not [w for w in res.profile.warnings if "tariff" in w]
    assert res.profile.as_of == "2025-12-31"


def test_letters_tilted_by_a_rounding_error_stay_words() -> None:
    """SYNTHETIC: a text matrix skewed by a rounding error made every letter a word of its own (SC-5.77)."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(595, 842))
    c.saveState()
    c.transform(1, 0.00001, 0.00001, 1, 60, 700)
    c.drawString(0, 0, "SYNTHETIC Quantity 1,234.50")
    c.restoreState()
    c.save()
    assert [ln.text for ln in read_pdf(buf.getvalue())[0].lines] == ["SYNTHETIC Quantity 1,234.50"]


def test_the_date_the_titles_repeat_beats_one_in_a_sentence() -> None:
    """SYNTHETIC: the date of a risk assessment in the text is not the date of the statement."""
    page = _page(
        [(40, "Relevé de compte")],
        [
            (
                40,
                "L’évaluation de votre tolérance au risque par votre conseiller remonte au 30/12/2014",
            )
        ],
        [(40, "Taux de rendement au 31 décembre 2015")],
        [(40, "Avoirs en portefeuille (au 31 décembre 2015)")],
    )
    assert classify([page]).as_of == "2015-12-31"


def test_a_short_american_date_keeps_its_month() -> None:
    assert _dated("Positions as of 06/30/24") == "2024-06-30"
    assert _dated("Positions au 31.12.25") == "2025-12-31"


def test_the_quantity_stands_before_the_name() -> None:
    """ "750 Deutsche ...": the number that opens the row is the quantity, a footnote is no name."""
    page = _page(
        [(40, "Anzahl"), (300, "Kurs in Euro"), (400, "Kurswert")],
        [(40, "750"), (60, "Alpha Werke 11)"), (300, "16,64"), (400, "12480,00")],
        [(40, "60"), (60, "3M Beta"), (300, "123,62"), (400, "7417,20")],
        gap=30,
    )
    got = [(h.name, h.quantity, h.price, h.value) for h in read_page(page)]
    assert got == [
        ("Alpha Werke", D("750"), D("16.64"), D("12480.00")),
        ("3M Beta", D("60"), D("123.62"), D("7417.20")),
    ]


def test_a_thin_space_groups_the_thousands() -> None:
    def cell(*parts: tuple[float, str]) -> Cell:
        words, text = [], ""
        for x, t in parts:
            words.append((len(text), (x, 0, x + 5 * len(t), 8)))
            text += t + " "
        return Cell(text.strip(), (parts[0][0], 0, words[-1][1][2], 8), words)

    line = Line(1, [cell((100, "12,87"), (130, "12"), (141, "865,00"))], "pdfplumber-text")
    assert [w.text for w in _words(line)] == ["12,87", "12 865,00"]
    apart = Line(1, [cell((100, "5"), (120, "865,00"), (160, "x"))], "pdfplumber-text")
    assert [w.text for w in _words(apart)] == ["5", "865,00", "x"]


def test_accrued_interest_under_the_value_title() -> None:
    titles = [(40, "Description"), (300, "Quantity"), (400, "Price"), (560, "Market Value")]
    below = [(560, "Accrued Interest (AI)")]
    row = [(40, "Alpha Bond 2030"), (300, "24,000.000"), (400, "102.8470"), (560, "24,683.28")]
    assert _read(titles, below, row, gap=10) == [
        ("Alpha Bond 2030", D("24000.000"), D("102.8470"), D("24683.28"))
    ]


TWO_YEARS = [
    [(300, "6/30/2024"), (500, "6/30/2025")],
    [(40, "Symbol"), (250, "Shares"), (350, "Market Value"), (450, "Shares"), (550, "Market Value")],
    [(40, "AAAA"), (250, "510"), (350, "55,574.70"), (450, "-"), (550, "-")],
    [(40, "BBBB"), (250, "1,180"), (350, "117,303.80"), (450, "1,270"), (550, "96,469.20")],
    [(40, "CCCC"), (250, "-"), (350, "-"), (450, "1,790"), (550, "145,365.90")],
    [(40, "Total"), (350, "172,878.50"), (550, "241,835.10")],
]
HELD = [("BBBB", D("1270"), None, D("96469.20")), ("CCCC", D("1790"), None, D("145365.90"))]


def test_of_two_years_side_by_side_the_later_is_held() -> None:
    assert _read(*TWO_YEARS) == HELD


def test_a_table_goes_on_without_its_titles() -> None:
    first, second = _page(*TWO_YEARS), _page(*TWO_YEARS[2:])
    assert read_page(second) == []
    got = [(h.name, h.quantity, h.price, h.value) for h in read_page(second, [first])]
    assert got == HELD


def test_the_name_beside_a_code_and_the_name_over_three_lines() -> None:
    titles = [(40, "Asset code"), (110, "Asset name"), (300, "Quantity"), (400, "Price"), (500, "Value")]
    row = [(40, "AAA"), (110, "Alpha Token"), (300, "20"), (400, "12.50"), (500, "250.00")]
    assert _read(titles, row) == [("Alpha Token", D("20"), D("12.50"), D("250.00"))]
    option = [
        [(40, "XYZ AUG28 21400")],
        [(40, "P (Exp: 2028-08-"), (300, "-10"), (400, "29.50"), (500, "-295.00")],
        [(40, "28)")],
    ]
    got = _read([(40, "Symbol"), (300, "Quantity"), (400, "Price"), (500, "Value")], *option, gap=10)
    assert got == [("XYZ AUG28 21400 P (Exp: 2028-08-28)", D("-10"), D("29.50"), D("-295.00"))]


def test_an_unread_row_does_not_give_its_name_to_the_next() -> None:
    row = [(40, "F 7.72 05/17/30"), (300, "40,000"), (400, "86.50"), (500, "34,600.00")]
    unread = [(40, "Beta Bond"), (300, "90,000"), (400, "10.00"), (500, "1.00")]
    assert _read(TITLES, unread, row) == [("F 7.72 05/17/30", D("40000"), D("86.50"), D("34600.00"))]


def test_a_name_over_several_lines_and_its_code_below() -> None:
    first = [(40, "Alpha World"), (300, "10"), (400, "50.00"), (500, "500.00")]
    second = [[(300, "20"), (400, "30.00"), (500, "600.00")], [(40, "Beta Holding")]]
    page = _page(
        [(40, "Name"), (300, "Quantity"), (400, "Price"), (500, "Value")],
        first,
        [(40, "Momentum Fund"), (500, "+0.77%")],
        [(40, "USD Acc.")],
        [(40, "ETF · ISIN IE00B4L5Y983")],
        *second,
        [(40, "Share · ISIN US0378331005")],
        gap=10,
    )
    # the white space between two holdings, and a name printed just under its figures
    for line, top in zip(page.lines, (10, 30, 40, 50, 60, 80, 84, 92), strict=True):
        for c in line.cells:
            c.bbox = (c.bbox[0], top, c.bbox[2], top + 8)
    assert [(h.name, h.isin, h.value) for h in read_page(page)] == [
        ("Alpha World Momentum Fund USD Acc.", "IE00B4L5Y983", D("500.00")),
        ("Beta Holding", "US0378331005", D("600.00")),
    ]


def test_an_amount_beside_a_quantity_and_a_price_is_the_value() -> None:
    rows = [
        [(40, "Alpha Corp"), (300, "174"), (400, "$146.88"), (500, "$25,557")],
        [(40, "Beta Corp"), (300, "75"), (400, "$85.52"), (500, "$6,414")],
    ]
    titles = [(40, "Company"), (300, "Shares"), (400, "Price"), (500, "Total Net Amount")]
    assert [r[0] for r in _read(titles, *rows)] == ["Alpha Corp", "Beta Corp"]
    paid = [(40, "Company"), (300, "Shares"), (400, "Price"), (500, "Dividend Amount")]
    assert _read(paid, *rows) == []


def test_centred_titles_and_cash_inside_the_total() -> None:
    got = _read(
        [(150, "Company"), (250, "Ticker"), (350, "Shares"), (500, "Market Value")],
        [(40, "Permian Resources Corporation"), (250, "PR"), (350, "3,700"), (500, "$64,269.00")],
        [(40, "Carpenter Technology Group"), (250, "CRS"), (350, "500"), (500, "$50,955.00")],
        [(40, "Delta Air Lines Inc."), (250, "DAL"), (350, "2,970"), (500, "$157,202.10")],
        [(40, "Cash"), (500, "$28,823.47")],
        [(40, "Total Holdings"), (500, "$301,249.57")],
    )
    assert [(r[0], r[3]) for r in got] == [
        ("Permian Resources Corporation", D("64269.00")),
        ("Carpenter Technology Group", D("50955.00")),
        ("Delta Air Lines Inc.", D("157202.10")),
        ("Cash", D("28823.47")),
    ]


BRITISH = [
    [
        (90, "Holding"),
        (110, "Security description"),
        (400, "Middle price"),
        (500, "Market value"),
        (580, "%"),
    ],
    [(40, "Software"), (500, "44,080"), (580, "8.10")],
    [(75, "1,450"), (110, "ALPHA SOFTWARE PLC"), (400, "£30.4XD"), (500, "44,080"), (580, "8.10")],
    [(110, "14.44p Ordinary Shares")],
    [(75, "1,200"), (110, "BETA BANK GROUP"), (400, "USD62.5 LTPCD"), (500, "60,000"), (580, "11.03")],
    [(110, "USD0.01 Common Stock")],
    [(75, "400"), (110, "GAMMA FOODS INC"), (400, "USD125.00 LTP"), (500, "40,000"), (580, "7.35")],
    [(110, "NPV Common Stock")],
    [(75, "800"), (110, "DELTA ENERGY INC"), (400, "USD50.00 LTP"), (500, "32,000"), (580, "5.88")],
    [(110, "USD1 Common Stock")],
]


def test_prices_with_quotation_codes_and_names_over_two_lines() -> None:
    """ "£30.4XD" and "USD62.5 LTPCD" are prices, "Holding" beside the names is the quantity, and the sector
    above a holding is none. Dollar prices fit a value in pounds at one same rate (1.25)."""
    assert _read(*BRITISH, gap=10.0) == [
        ("ALPHA SOFTWARE PLC 14.44p Ordinary Shares", D(1450), D("30.4"), D(44080)),
        ("BETA BANK GROUP USD0.01 Common Stock", D(1200), D("62.5"), D(60000)),
        ("GAMMA FOODS INC NPV Common Stock", D(400), D("125.00"), D(40000)),
        ("DELTA ENERGY INC USD1 Common Stock", D(800), D("50.00"), D(32000)),
    ]


def test_a_page_full_of_holdings_needs_no_table_model() -> None:
    page = _page(*BRITISH, gap=10.0)
    facts = _add_titled_holdings(
        [page], DocumentProfile(doc_type=DocType.PORTFOLIO_STATEMENT, type_score=1), []
    )
    assert _full_of_holdings([page], facts) == {1}
    assert _full_of_holdings([page], facts[:2]) == set()


def test_the_next_holding_is_not_the_second_half_of_a_name() -> None:
    names = ["Alpha AG", "Beta AG", "Gamma AG"]
    rows = [
        [(40, n), (300, f"{i}00"), (400, "10.00"), (500, f"{i}'000.00")] for i, n in enumerate(names, start=1)
    ]
    titles = [(40, "Titel"), (300, "Anzahl"), (400, "Kurs"), (500, "Kurswert")]
    assert [name for name, *_ in _read(titles, *rows, gap=10.0)] == names


def test_a_currency_in_the_name_of_a_bond_is_not_that_of_the_table() -> None:
    page = _page([(40, "Valori in euro")], [(40, "BTP USD 2026"), (500, "162.611")])
    line = page.lines[1].text
    assert _printed_currency([page], {line: "BTP USD 2026"}) == "EUR"
    assert _printed_currency([page]) is None
