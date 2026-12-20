"""A price list prints the unit once in a type cell beside the figure: "Comm. %" then "0,195" in the value
column. The figure is a rate, not an amount. SYNTHETIC lines."""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, *cells: tuple[float, str]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 4.5 * len(t), y + 7)) for x, t in cells], "pdfplumber-text")


def _page() -> list[PageInfo]:
    lines = [
        _row(60, (50, "SYNTHETIC COMMISSIONI DI NEGOZIAZIONE: operazioni allo sportello")),
        _row(76, (290, "Tipo"), (380, "Valore")),
        _row(92, (50, "Azioni Italia"), (300, "Comm. %"), (520, "0,195")),
        _row(104, (290, "Comm. minima EUR"), (520, "3,50")),
        _row(116, (290, "Comm. massima EUR"), (520, "20,00")),
        _row(128, (50, "Obbligazioni estere"), (300, "Comm. %"), (520, "0,30")),
        _row(140, (290, "Comm. minima EUR"), (520, "18,00")),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_figure_beside_a_percent_unit_cell_is_a_rate() -> None:
    got = {f.value: f for f in find_fees(_page(), price_list=True)}
    assert got["0.195"].field == "rate_pct" and got["0.30"].field == "rate_pct"
    assert got["3.50"].field == "amount" and got["18.00"].field == "amount"
