"""Per-fund rows of a cost report are fees in its fee columns. SYNTHETIC lines.

An ex-post cost report lists each fund (name and ISIN) with its average holding, its ongoing-cost rate,
and the same weight and amount columns the cost rows above it use. The ISIN marks a holding row, which a
statement's position list also has; here the columns are fee columns, proven by the rows above.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo

RIGHT = (340.0, 425.0, 495.0, 566.0)


def _row(y: float, label: str, values: tuple[str, ...]) -> Line:
    cells = [Cell(label, (30.0, y, 30.0 + 4.5 * len(label), y + 7))]
    cells += [Cell(t, (x - 4.5 * len(t), y, x, y + 7)) for x, t in zip(RIGHT, values, strict=True) if t]
    return Line(1, cells, "pdfplumber-text")


def _report() -> list[PageInfo]:
    lines = [
        _row(60, "SYNTHETIC Laufende Kosten", ("", "", "Gewichtung [%]", "Betrag in EUR")),
        _row(70, "Kosten der Dienstleistung", ("", "", "1,28%", "1 468,10 EUR")),
        _row(80, "- Servicegebühr", ("", "", "1,25%", "1 432,10 EUR")),
        _row(90, "Kosten des Finanzinstruments", ("Durchschnittsbestand", "Laufende Kosten", "", "")),
        _row(100, "- Musterfonds A (LU1234567890)", ("€ 11 488,16", "1,68%", "0,17%", "193,00 EUR")),
        _row(110, "- Musterfonds B (LU2345678901)", ("€ 8 951,13", "1,40%", "0,16%", "178,22 EUR")),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_fund_row_values_in_fee_columns_are_fees() -> None:
    got = {f.value: f for f in find_fees(_report())}
    assert {"1.68", "0.17", "193.00", "1.40", "0.16", "178.22"} <= set(got)
    assert "Musterfonds A (LU1234567890)" in got["193.00"].label


def test_fund_row_holding_amount_is_not_a_fee() -> None:
    got = {f.value for f in find_fees(_report())}
    assert not {"11488.16", "8951.13"} & got


def test_position_list_without_fee_columns_stays_out() -> None:
    lines = [
        _row(60, "SYNTHETIC Depotauszug Kosten", ("", "", "Kurs", "Kurswert")),
        _row(70, "Musterfonds A (LU1234567890)", ("", "", "101,25", "11 488,16")),
    ]
    assert find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]) == []
