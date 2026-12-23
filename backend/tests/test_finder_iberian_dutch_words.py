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
