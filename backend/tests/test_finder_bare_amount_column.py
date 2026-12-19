"""A bare integer in a column that prints money on other rows is an amount. SYNTHETIC lines.

An illustration grid prints "125" on one row and "1,250" two rows down, right-aligned in one "Cost"
column, with the percentage beside each. The small figures have no separator and no currency; the column
says what they are.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo

RIGHT = (260.0, 330.0, 400.0, 470.0)  # right edges of the four value columns


def _row(y: float, label: str, values: tuple[str, ...]) -> Line:
    cells = [Cell(label, (70.0, y, 70.0 + 5 * len(label), y + 8))] if label else []
    cells += [Cell(t, (x - 5 * len(t), y, x, y + 8)) for x, t in zip(RIGHT, values, strict=False)]
    return Line(1, cells, "pdfplumber-text")


def _page(rows: list[Line]) -> list[PageInfo]:
    head = [
        Line(1, [Cell("SYNTHETIC transaction costs", (70.0, 60.0, 220.0, 68.0))], "pdfplumber-text"),
        _row(90, "", ("Cost", "% Notional", "Cost", "% Notional")),
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", head + rows)]


def test_bare_integer_aligned_with_money_of_its_column_is_an_amount() -> None:
    pages = _page(
        [
            _row(100, "Tier one", ("125", "0.0013%", "250", "0.0025%")),
            _row(110, "Tier two", ("625", "0.0063%", "1,250", "0.0125%")),
            _row(120, "Tier three", ("1,250", "0.0125%", "2,500", "0.0250%")),
        ]
    )
    got = {(f.value, f.field) for f in find_fees(pages)}
    assert {("125", "amount"), ("250", "amount"), ("625", "amount")} <= got


def test_bare_integer_under_the_header_of_a_money_column_of_its_row_is_an_amount() -> None:
    """The first "Cost" column never reaches a thousand; the second one, same header, prints money."""
    pages = _page(
        [
            _row(100, "Tier one", ("101", "0.0010%", "3,124", "0.0312%")),
            _row(110, "Tier two", ("135", "0.0014%", "4,165", "0.0417%")),
        ]
    )
    got = {(f.value, f.field) for f in find_fees(pages)}
    assert {("101", "amount"), ("135", "amount")} <= got


def test_bare_integer_in_a_column_without_money_stays_out() -> None:
    """A count column beside a money column: nothing says the counts are amounts."""
    head = [
        Line(1, [Cell("SYNTHETIC transaction costs", (70.0, 60.0, 220.0, 68.0))], "pdfplumber-text"),
        _row(90, "", ("Trades", "Cost")),
    ]
    rows = [_row(100, "Tier one", ("12", "1,250")), _row(110, "Tier two", ("40", "2,500"))]
    fees = find_fees([PageInfo(1, 595.0, 842.0, "pdfplumber-text", head + rows)])
    assert {f.value for f in fees} == {"1250", "2500"}
