"""A cost grid's cells name their column: group header, unit header and row (SC-5.12 follow-up).

SYNTHETIC lines in the layout of an ex-post cost overview: one row per cost type, two column groups
("one-off", "ongoing"), each with an amount and a percent column whose unit is printed in the header only.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo

X = (230.0, 295.0, 355.0, 415.0)  # left edges of the four value columns


def _line(y: float, cells: list[tuple[float, str]]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 5.5 * len(t), y + 9)) for x, t in cells], "pdfplumber-text")


def _grid(last_unit: str = "in %") -> list[PageInfo]:
    lines = [
        _line(60, [(70, "SYNTHETIC Kostenübersicht")]),
        _line(90, [(X[0], "Einmalige Kosten"), (X[2], "Laufende Kosten")]),
        _line(101, [(X[0], "in EUR"), (X[1], "in %"), (X[2], "in EUR"), (X[3] + 8, last_unit)]),
        _line(120, [(70, "Dienstleistungskosten"), (X[0], "97,80"), (X[1], "0,01")]),
        _line(
            131, [(70, "Produktkosten"), (X[0], "4.877,26"), (X[1], "0,69"), (X[2], "403,00"), (X[3], "1,72")]
        ),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_grid_cell_label_carries_group_and_unit_header() -> None:
    by_value = {f.value: f for f in find_fees(_grid())}
    assert by_value["403.00"].label.endswith("Produktkosten | Laufende Kosten in EUR")
    assert by_value["97.80"].label.endswith("Dienstleistungskosten | Einmalige Kosten in EUR")
    # the second column of a group has no group title right above it: the title owns the band up to the next
    assert by_value["0.69"].label.endswith("Produktkosten | Einmalige Kosten in %")
    assert by_value["1.72"].label.endswith("Produktkosten | Laufende Kosten in %")
    assert by_value["1.72"].field == "rate_pct" and by_value["403.00"].field == "amount"


def test_single_header_row_is_unchanged() -> None:
    lines = [
        _line(60, [(70, "SYNTHETIC Gebühren")]),
        _line(84, [(70, "Leistung"), (X[0], "Preis in CHF")]),
        _line(101, [(70, "Depotgebühr"), (X[0], "120.00")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [f.label for f in fees] == ["SYNTHETIC Gebühren › Depotgebühr | Preis in CHF"]


def test_invested_amount_row_under_a_cost_header_is_not_a_fee() -> None:
    lines = [
        _line(60, [(70, "SYNTHETIC Kosten im Zeitverlauf")]),
        _line(84, [(X[0], "Hinzu kommen Risikokosten"), (X[2], "Gesamtkosten")]),
        _line(95, [(X[0], "in der Höhe von CHF"), (X[2], "in CHF")]),
        _line(114, [(70, "Einmaleinlage"), (X[0], "CHF 60 000.–")]),
        _line(125, [(70, "Abschlusskosten"), (X[0], "37.00"), (X[2], "412.00")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert sorted(f.value for f in fees) == ["37.00", "412.00"]


def test_printed_zero_in_a_column_that_prints_amounts_on_other_rows_is_a_figure() -> None:
    """SYNTHETIC grid without unit headers: "0" beside "0%" is the amount of its column, which prints
    "-51.32" on another row. Other bare numbers in such a column (a year index) stay out."""
    lines = [
        _line(60, [(70, "SYNTHETIC Costi relativi al servizio")]),
        _line(90, [(70, "Costi una tantum"), (X[0] + 12, "0"), (X[1], "0%"), (X[2] + 12, "0"), (X[3], "0%")]),
        _line(105, [(70, "Costi di transazione"), (X[0], "-51.32"), (X[1], "-1.01%"), (X[2], "-51.33")]),
        _line(120, [(70, "Anno dei costi"), (X[0] + 10, "12"), (X[2] + 10, "13")]),
    ]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)])
    assert [(f.value, f.field) for f in fees if "tantum" in f.label] == [
        ("0", "amount"),
        ("0", "rate_pct"),
        ("0", "amount"),
        ("0", "rate_pct"),
    ]
    assert not [f for f in fees if f.value in ("12", "13")]
