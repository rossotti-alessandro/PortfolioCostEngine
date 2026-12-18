"""A table that repeats its column headers names each section in the first cell of the header row.

SYNTHETIC lines of an ex-post cost report: "Einmalige Kosten | Anteil | Betrag" opens the first block of
rows and "Laufende Kosten | Anteil | Betrag" the second. The first cells are the section titles of the
rows under them; a one-cell title further up is not.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, label: str, a: str, b: str) -> Line:
    cells = [Cell(label, (30.0, y, 30.0 + 4.5 * len(label), y + 7))]
    cells += [Cell(t, (x - 4.5 * len(t), y, x, y + 7)) for x, t in ((495.0, a), (566.0, b))]
    return Line(1, cells, "pdfplumber-text")


def _page(second_header: Line) -> list[PageInfo]:
    lines = [
        Line(1, [Cell("SYNTHETIC Kostenausweis", (30.0, 40.0, 150.0, 47.0))], "pdfplumber-text"),
        _row(60, "Einmalige Kosten", "Anteil", "Betrag"),
        _row(70, "Transaktionsentgelt", "0,02%", "22,98 EUR"),
        second_header,
        _row(100, "Servicepauschale", "1,25%", "1 432,10 EUR"),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_first_cell_of_a_repeated_header_row_is_the_section_title() -> None:
    got = {f.value: f.label for f in find_fees(_page(_row(90, "Laufende Kosten", "Anteil", "Betrag")))}
    assert got["1.25"] == "Laufende Kosten › Servicepauschale | Anteil"
    assert got["1432.10"] == "Laufende Kosten › Servicepauschale | Betrag"
    assert got["0.02"] == "Einmalige Kosten › Transaktionsentgelt | Anteil"


def test_header_row_printed_once_names_no_section() -> None:
    """ "Leistung | Anteil | Betrag" printed once is the title of the label column, not a section."""
    lines = [
        Line(1, [Cell("SYNTHETIC Kostenausweis", (30.0, 40.0, 150.0, 47.0))], "pdfplumber-text"),
        _row(52, "Leistung", "Anteil", "Betrag"),
        _row(70, "Transaktionsentgelt", "0,02%", "22,98 EUR"),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert fees[0].label == "SYNTHETIC Kostenausweis › Transaktionsentgelt | Anteil"
