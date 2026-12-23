"""Fee words of Spanish, Catalan, Portuguese and Dutch price lists. SYNTHETIC lines.

A price list in these languages names its fees "comisión", "comissió", "comissão", "gastos", "despeses",
"tarief", "provisie" or "bewaarloon": none of the English, German, French or Italian fee words. Without
them the finder read no row of such a page at all.
"""

from __future__ import annotations

import pytest

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, label: str, value: str = "") -> Line:
    cells = [Cell(label, (38.0, y, 38.0 + 4.5 * len(label), y + 8))]
    if value:
        cells.append(Cell(value, (398.0, y, 398.0 + 4.5 * len(value), y + 8)))
    return Line(1, cells, "pdfplumber-text")


@pytest.mark.parametrize(
    ("title", "row", "minimum"),
    [
        ("SYNTHETIC Comissões de guarda de títulos", "Comissão por conta", "Mín. 7,50 €"),
        ("SYNTHETIC Comisiones de custodia de valores", "Comisión por cuenta", "Mínimo 7,50 €"),
        ("SYNTHETIC Comissions de custòdia de valors", "Comissió per compte", "Mínim 7,50 €"),
        ("SYNTHETIC Tarieven bewaarloon effecten", "Provisie per rekening", "Minimum 7,50 €"),
    ],
)
def test_price_list_rows_in_iberian_and_dutch_are_read(title: str, row: str, minimum: str) -> None:
    lines = [_row(60, title), _row(80, row, "0,42%"), _row(91, minimum)]
    got = {f.value for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)], price_list=True)}
    assert "0.42" in got


def test_bare_number_under_a_percent_of_column_is_a_rate() -> None:
    """SYNTHETIC Spanish price list: the unit is printed once over the column ("% sobre" / "efectivo")."""
    lines = [
        _row(60, "SYNTHETIC Tarifas de suscripción de valores"),
        Line(1, [Cell("% sobre", (398.0, 70.0, 430.0, 78.0))], "pdfplumber-text"),
        Line(1, [Cell("efectivo", (398.0, 79.0, 434.0, 87.0))], "pdfplumber-text"),
        _row(95, "- Suscripción de valores de Renta Fija.", "0,60"),
    ]
    got = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)], price_list=True)
    fact = next(f for f in got if f.value == "0.60")
    assert fact.field == "rate_pct"


def test_isin_market_row_of_a_transfer_price_list_is_a_fee() -> None:
    """SYNTHETIC Catalan price list: "ISIN nacional" names the market of the securities moved out, not a
    position's ISIN, so the row is no position row."""
    lines = [
        _row(60, "SYNTHETIC Fullet de tarifes: comissió de traspàs"),
        _row(80, "Sortida de posicions ISIN NACIONAL", "0,60%"),
        _row(91, "Sortida de posicions ISIN INTERNACIONAL", "0,90%"),
    ]
    got = {f.value for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)], price_list=True)}
    assert {"0.60", "0.90"} <= got


def test_row_naming_an_isin_is_still_no_fee() -> None:
    """SYNTHETIC: a position row that names the ISIN keeps its veto."""
    lines = [
        _row(60, "SYNTHETIC Comissió de custòdia"),
        _row(80, "ISIN XS0000000000 Bond", "0,60%"),
    ]
    got = {f.value for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)], price_list=True)}
    assert "0.60" not in got
