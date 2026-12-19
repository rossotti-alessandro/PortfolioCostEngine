"""Dash-led rows under a parent label that ends in a colon. SYNTHETIC lines.

"Azioni: / - via telefono | 0,30% (min . 18,00)" printed right under "- vendita automatica | 5,00" of the
group before: the dash row above prints its own figure, so it is a row of its own and no line of this label.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, label: str, value: str = "", x: float = 398.0) -> Line:
    cells = [Cell(label, (38.0, y, 38.0 + 4.5 * len(label), y + 8))]
    if value:
        cells.append(Cell(value, (x, y, x + 4.5 * len(value), y + 8)))
    return Line(1, cells, "pdfplumber-text")


def test_dash_row_with_its_own_figure_is_no_line_of_the_next_label() -> None:
    lines = [
        _row(60, "SYNTHETIC Commissioni di compravendita"),
        _row(80, "Diritti di opzione:"),
        _row(91, "- via telefono", "0,40% (min . 18,00)"),
        _row(102, "- vendita automatica per diritti non esercitati", "5,00", 423.0),
        _row(113, "Azioni Esempio:"),
        _row(124, "- via telefono", "0,30% (min . 18,00)"),
        _row(135, "- via Internet", "0,19% (min . 7,00 - max 29,00)", 378.0),
    ]
    facts = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    got = {f.value: f for f in facts}
    assert "Azioni Esempio" in got["0.30"].label
    assert "vendita automatica" not in got["0.30"].label
    low = next(f for f in facts if f.value == "18.00" and f.evidence.bbox[1] > 120)
    assert "Azioni Esempio" in low.label and "vendita automatica" not in low.label


def test_parent_label_ending_in_a_colon_heads_every_dash_row_under_it() -> None:
    lines = [
        _row(60, "SYNTHETIC Commissioni di compravendita"),
        _row(80, "Titoli di Stato:"),
        _row(91, "- via telefono", "0,40% (min . 18,00)"),
        _row(102, "- vendita automatica", "5,00", 423.0),
        _row(113, "Azioni Esempio:"),
        _row(124, "- via telefono", "0,30% (min . 18,00)"),
        _row(135, "- via Internet", "0,19% (min . 7,00 - max 29,00)", 378.0),
    ]
    got = {f.value: f for f in find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])}
    for value in ("0.19", "7.00", "29.00"):
        assert "Azioni Esempio" in got[value].label
        assert "Titoli di Stato" not in got[value].label
