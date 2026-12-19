"""Rows of a price scale labelled only by a band of money, far under their column titles. SYNTHETIC lines.

"Da 1.001 a 1.500 EUR | 9,9 USD | 9,9 USD": the amounts in the first cell are the band, the row label; the
prices are the other cells. On a long page the column titles are printed once, many rows above.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, label: str, *values: str) -> Line:
    cells = [Cell(label, (60.0, y, 60.0 + 4.5 * len(label), y + 7))]
    cells += [Cell(t, (x, y, x + 4.5 * len(t), y + 7)) for x, t in zip((280.0, 440.0), values, strict=False)]
    return Line(1, cells, "pdfplumber-text")


def _page(lines: list[Line]) -> list[PageInfo]:
    return [PageInfo(1, 595.0, 2000.0, "pdfplumber-text", lines)]


def test_band_amounts_in_the_row_label_are_no_fees() -> None:
    lines = [
        _row(60, "SYNTHETIC Commissioni di negoziazione"),
        _row(70, "Fino a 500 EUR", "15,9 USD", "15,9 USD"),
        _row(80, "Da 501 a 1.000 EUR", "12,9 USD", "12,9 USD"),
        _row(90, "Da 1.001 1.500 EUR", "9,9 USD", "9,9 USD"),
        _row(100, "Oltre 2.000 EUR", "6,9 USD", "6,9 USD"),
        _row(110, "2.001 bis 5.000", "5,9 USD", "5,9 USD"),
    ]
    facts = find_fees(_page(lines))
    assert sorted(f.value for f in facts) == sorted(["12.9", "15.9", "5.9", "6.9", "9.9"] * 2)
    assert all("Da 1.001 1.500 EUR" in f.label for f in facts if f.value == "9.9")
    assert all("Oltre 2.000 EUR" in f.label for f in facts if f.value == "6.9")


def test_fee_limit_in_the_row_label_stays_a_fee() -> None:
    lines = [
        _row(60, "SYNTHETIC Commissione minima di 5 EUR", "0,19%"),
        _row(70, "Spese fino a 30 EUR", "0,25%"),
    ]
    assert sorted(f.value for f in find_fees(_page(lines))) == ["0.19", "0.25", "30", "5"]


def test_column_titles_reach_the_rows_of_a_long_grid() -> None:
    lines = [
        _row(50, "SYNTHETIC Mercati", "Commissione Fissa", "Commissione Variabile"),
        *(_row(60 + 10 * k, f"Mercato {k}", f"{k + 1},5 EUR", f"{k + 1},7 EUR") for k in range(75)),
    ]
    got = {f.value: f for f in find_fees(_page(lines))}
    assert "Commissione Fissa" in got["75.5"].label
    assert "Commissione Variabile" in got["75.7"].label


def test_cost_range_that_ends_in_a_band_word_stays_a_fee() -> None:
    # "EUR 43 bis" over "EUR 53": the first printed cell of the line is a value of a cost range, no label
    lines = [
        _row(60, "SYNTHETIC Kosten insgesamt"),
        Line(
            1,
            [
                Cell(t, (x, 70.0, x + 4.5 * len(t), 77.0))
                for x, t in ((256.0, "EUR 43 bis"), (361.0, "EUR 2.427 bis"), (468.0, "EUR 3.507 bis"))
            ],
            "pdfplumber-text",
        ),
    ]
    assert sorted(f.value for f in find_fees(_page(lines))) == ["2427", "3507", "43"]
