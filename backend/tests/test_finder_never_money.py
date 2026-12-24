"""Numbers that look like money and are no fee: days, hours, codes, traded sums (SC-5.61). SYNTHETIC rows."""

from __future__ import annotations

import pytest

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, *cells: tuple[float, str]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 5.0 * len(t), y + 9)) for x, t in cells], "pdfplumber-text")


def _values(*lines: Line) -> list[str]:
    facts = find_fees([PageInfo(1, 595, 842, "pdfplumber-text", list(lines))])
    return [f.value or "" for f in facts]


@pytest.mark.parametrize(
    ("text", "fees"),
    [
        (
            "Depotgebühr 12,50 EUR, Abrechnung auf Basis des Bestands am 31.03., 30.06., 30.09., 31.12.",
            ["12.50"],
        ),
        ("Gebührenfreie Service Line, Montag bis Freitag von 8.30 bis 17.30 Uhr", []),
        ("Depotgebühr 101 580.000 (Fassung Feb. 2026)", []),
        ("Management fees and charges: call 1 800 465-3863", []),
        ("Transfer fee S$10.70 inclusive of 7% GST", ["10.70"]),
        ("Orderentgelt 25,00 EUR abzgl. 15 % Viel-Trader-Rabatt", ["25.00"]),
        ("Montant minimal de versement initial 500 €", []),
    ],
)
def test_only_the_fee_of_the_line_is_read(text: str, fees: list[str]):
    assert _values(_row(100, (40, "Fees and charges / Gebühren")), _row(120, (40, text))) == fees


def test_tax_on_top_of_a_price_stays_and_a_price_may_look_like_a_day():
    assert _values(_row(100, (40, "Depotgebühr 1,5 % zzgl. 20 % USt"))) == ["1.5", "20"]
    assert _values(_row(100, (40, "Depotgebühr")), _row(120, (40, "Gebühr pro Auftrag"), (300, "10.03"))) == [
        "10.03"
    ]


def test_a_band_of_sums_in_the_first_cell_is_no_fee():
    lines = [
        _row(80, (40, "Brokerage commission")),
        _row(100, (40, "Principal amount"), (200, "Commission rate")),
        _row(120, (40, "$0 - $10,000"), (200, "$40 + 1.20% of principal")),
        _row(140, (40, "$100,001 and above"), (200, "$150 + 0.35% of principal")),
    ]
    assert _values(*lines) == ["40", "1.20", "150", "0.35"]


def test_a_range_of_costs_keeps_both_ends():
    lines = [_row(100, (40, "Commission per order")), _row(120, (40, "Custody fee"), (300, "$20 - $1,500"))]
    assert _values(*lines) == ["20", "1500"]
