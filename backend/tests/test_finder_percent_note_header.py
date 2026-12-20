"""OCR boxes "in %²" over a percent column as two cells, "in" and "%2"; the sign with its footnote mark
still names the column's unit, so the bare figure under it is a rate. SYNTHETIC lines."""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, *cells: tuple[float, str]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 4.5 * len(t), y + 7)) for x, t in cells], "rapidocr", 0.95)


def _page() -> list[PageInfo]:
    lines = [
        _row(500, (69, "SYNTHETIC Kostenübersicht auf Depotebene nach einmaligen und laufenden Kosten")),
        _row(543, (235, "Einmalige Kosten"), (354, "Laufende Kosten")),
        _row(553, (236, "in EUR"), (292, "in %1"), (354, "in EUR"), (411, "in"), (422, "%2")),
        _row(572, (69, "Dienstleistungskosten"), (240, "97,80"), (297, "0,01")),
        _row(643, (70, "Gesamtkosten"), (225, "4.975,06"), (297, "0,71"), (354, "403,00"), (415, "1,72")),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_bare_figure_under_a_split_percent_header_with_footnote_is_a_rate() -> None:
    got = {f.value: f for f in find_fees(_page())}
    assert got["1.72"].field == "rate_pct" and "Laufende Kosten" in got["1.72"].label
    assert got["403.00"].field == "amount"
