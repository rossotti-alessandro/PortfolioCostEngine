"""Holdings a document prints twice, or in letters nobody can decode (SC-5.99). Every page is SYNTHETIC."""

from io import BytesIO

import pytest
from reportlab.pdfgen import canvas

from pce.extraction.layout import _has_text
from pce.extraction.parsers import extract

Row = tuple[str, ...]


def _pdf(*pages: list[Row | str], columns: tuple[int, ...]) -> bytes:
    """One page per list: a text is a line of its own, a tuple a row (the first cell left, the rest right)."""
    buffer = BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=(842, 595))
    for lines in pages:
        pdf.setFont("Helvetica", 8)
        y = 560
        for line in lines:
            if isinstance(line, str):
                pdf.drawString(40, y, line)
            else:
                pdf.drawString(40, y, line[0])
                for x, text in zip(columns, line[1:], strict=False):
                    pdf.drawRightString(x, y, text)
            y -= 16
        pdf.drawString(40, 20, "SYNTHETIC")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def _read(data: bytes) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """The holdings counted, the ones that wait for a person, and the warnings."""
    result, _ = extract("synthetic.pdf", data)
    held = [f for f in result.facts if f.kind == "position"]
    counted = {f.label: f.value for f in held if not f.review}
    return counted, {f.label: f.value for f in held if f.review}, result.profile.warnings


LOT_TITLES = ("Description", "Quantity", "Unit Cost", "Price", "Market Value")
LOT_COLUMNS = (300, 400, 500, 620)


def test_numbered_lots_below_a_holding_are_not_counted_on_either_page():
    first = [
        "Portfolio statement as of June 30, 2026",
        LOT_TITLES,
        ("Alpine Core Equity ETF", "300.000", "$70.000", "$80.000", "$24,000.00"),
        ("LOT 1", "100.000", "$60.000", "$80.000", "$8,000.00"),
        ("LOT 2", "150.000", "$75.000", "$80.000", "$12,000.00"),
    ]
    second = [
        LOT_TITLES,
        ("LOT 3", "50.000", "$75.000", "$80.000", "$4,000.00"),
        ("Lakeside Bond Fund", "500.000", "$10.000", "$11.000", "$5,500.00"),
    ]
    counted, waiting, _ = _read(_pdf(first, second, columns=LOT_COLUMNS))  # "$": which dollar is asked
    assert counted | waiting == {"Alpine Core Equity ETF": "24000.00", "Lakeside Bond Fund": "5500.00"}


def test_numbered_lots_without_their_holding_stay():
    page = [
        "Portfolio statement as of June 30, 2026",
        LOT_TITLES,
        ("LOT 1 Alpine wine", "100.000", "$60.000", "$80.000", "$8,000.00"),
        ("LOT 2 Lakeside wine", "150.000", "$75.000", "$90.000", "$13,500.00"),
    ]
    counted, waiting, _ = _read(_pdf(page, columns=LOT_COLUMNS))
    assert {"8000.00", "13500.00"} <= set((counted | waiting).values())


LIST_TITLES = ("Strumento finanziario", "Quantità", "Prezzo", "Valore")
OPENING = [
    ("Fondo Alpino Obbligazionario", "100,00", "93,00", "9.300,00"),
    ("Fondo Lago Azionario", "200,00", "50,00", "10.000,00"),
    ("Fondo Ponte Bilanciato", "50,00", "40,00", "2.000,00"),
]
CLOSING = [
    ("Fondo Alpino Obbligazionario", "100,00", "95,00", "9.500,00"),
    ("Fondo Lago Azionario", "210,00", "52,00", "10.920,00"),
    ("Fondo Valle Monetario", "30,00", "101,00", "3.030,00"),
]


@pytest.mark.parametrize("opening", ["01/01/2025", "1° gennaio 2025"])
def test_the_list_of_1_january_is_not_added_to_the_one_of_31_december(opening):
    page = [
        f"Alla data del {opening} il portafoglio titoli era così composto:",
        LIST_TITLES,
        *OPENING,
        "Alla data del 31/12/2025 il portafoglio titoli era così composto:",
        LIST_TITLES,
        *CLOSING,
    ]
    counted, _, warnings = _read(_pdf(page, columns=(300, 420, 540)))
    assert counted == {
        "Fondo Alpino Obbligazionario": "9500.00",
        "Fondo Lago Azionario": "10920.00",
        "Fondo Valle Monetario": "3030.00",
    }
    assert any("two dates" in w for w in warnings)


def test_two_different_lists_of_two_dates_are_both_counted():
    other = [
        ("Fondo Torre Immobiliare", "10,00", "500,00", "5.000,00"),
        ("Fondo Bosco Materie Prime", "20,00", "60,00", "1.200,00"),
        ("Fondo Riva Alternativo", "15,00", "80,00", "1.200,00"),
    ]
    page = [
        "Alla data del 30/11/2025 il portafoglio titoli era così composto:",
        LIST_TITLES,
        *other,
        "Alla data del 31/12/2025 il portafoglio titoli era così composto:",
        LIST_TITLES,
        *CLOSING,
    ]
    counted, _, warnings = _read(_pdf(page, columns=(300, 420, 540)))
    assert len(counted) == 6
    assert not any("two dates" in w for w in warnings)


def test_the_market_value_counts_and_not_the_book_value_beside_it():
    page = [
        "Portafoglio titoli al 31/12/2025",
        ("Titolo", "Numero Quote", "Valore di bilancio", "Valore di mercato"),
        ("Fondo Alpino Obbligazionario", "491.929", "6.933.697", "8.913.746"),
        ("Fondo Lago Azionario", "232.702", "5.768.136", "7.897.906"),
        ("Fondo Ponte Bilanciato", "220.547", "5.552.702", "6.939.511"),
        ("TOTALE", "945.178", "18.254.535", "23.751.163"),
    ]
    counted, waiting, _ = _read(_pdf(page, columns=(300, 420, 540)))
    assert {"8913746", "7897906", "6939511"} <= set((counted | waiting).values())
    assert not {"6933697", "5768136", "5552702"} & set((counted | waiting).values())


def test_a_table_of_asset_classes_waits_for_a_person():
    page = [
        "Performance Summary: Asset Class as of 12/31/2025",
        ("Category", "% of Holdings", "Market Value", "1 Yr"),
        ("Cash and Equivalents", "3.2%", "628,645.46", "4.2%"),
        ("Fixed Income", "45.1%", "9,012,722.58", "6.9%"),
        ("Equity", "49.8%", "9,953,921.01", "13.5%"),
        ("Real Assets", "2.0%", "392,765.24", "11.8%"),
        ("Total Holdings", "100.0%", "19,988,054.29", "9.6%"),
    ]
    counted, _, _ = _read(_pdf(page, columns=(300, 420, 540)))
    assert counted == {}


def test_purchases_of_the_year_are_not_proposed():
    names = [
        "BTP 01/03/2037 0,95%",
        "BTP 30/04/2045 1,50%",
        "Allianz perpetual 2,625%",
        "Achmea perpetual 6,125%",
        "Ethias perpetual 4,75%",
    ]
    rows = [(n, f"{7 - i}.092.{100 + i}") for i, n in enumerate(names)]
    title = "Strumenti finanziari immobilizzati: movimentazione del portafoglio titoli"
    held = _pdf([title, ("Titolo", "Valore"), *rows], columns=(420,))
    moved = _pdf([title, ("Titolo", "Valore"), ("Acquisti", "27.460.510"), *rows], columns=(420,))
    assert len(_read(held)[1]) == 5
    assert _read(moved)[:2] == ({}, {})


@pytest.mark.parametrize(
    ("text", "readable"),
    [
        ("Market value of the holdings 1,234.56", True),
        ("\uf020\uf021\uf022\uf023 " * 20, False),
        ("(cid:12)(cid:40)(cid:7)" * 20, False),
        ("\uf0b7 Market value of the holdings 1,234.56", True),  # a bullet drawn with a symbol font
        ("  \n ", False),
    ],
)
def test_a_text_layer_without_real_characters_is_no_text(text, readable):
    assert _has_text(text) is readable
