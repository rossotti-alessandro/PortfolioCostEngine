"""Price lists that print a rate and its minimum in one cell, "0,90/25,00" (SC-5.59). SYNTHETIC rows."""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, *cells: tuple[float, str]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 5.0 * len(t), y + 9)) for x, t in cells], "pdfplumber-text")


def _facts(title: str):
    lines = [
        _row(60, (50, "Preise für den An- und Verkauf von Wertpapieren")),
        _row(80, (50, "Vertriebsweg"), (300, "Filiale"), (480, "Online")),
        _row(100, (50, "Aktien, Zertifikate,"), (300, title)),
        _row(112, (50, "Genussscheine"), (300, "Euro")),
        _row(130, (300, "0,90/25,00"), (480, "0,45/12,50")),
    ]
    return find_fees([PageInfo(1, 595, 842, "pdfplumber-text", lines)], price_list=True)


def test_both_figures_are_read_with_the_row_label_printed_above_them():
    facts = _facts("% vom Kurswert / Mindestentgelt pro Transaktion in")
    assert [(f.field, f.value, f.currency) for f in facts] == [
        ("rate_pct", "0.90", None),
        ("amount", "25.00", "EUR"),
        ("rate_pct", "0.45", None),
        ("amount", "12.50", "EUR"),
    ]
    assert all("Aktien, Zertifikate, Genussscheine" in f.label for f in facts)


def test_without_a_two_part_title_the_cell_stays_unread():
    assert _facts("Verhältnis der Teilrechte") == []
