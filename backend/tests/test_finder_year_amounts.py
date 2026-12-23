"""Amounts that look like a year: SYNTHETIC rows built in code, no real document.

"1 965,00" is an amount between 1,900 and 2,100 printed with decimals: a year never has them.
"""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[tuple[float, list[tuple[float, str]]]]) -> PageInfo:
    """A SYNTHETIC page: ``(top, [(left, text), ...])`` per line, 8 pt high, 4.5 pt per character."""
    lines = [
        Line(page=1, cells=[Cell(t, (x, y, x + 4.5 * len(t), y + 8)) for x, t in cells], engine="synthetic")
        for y, cells in rows
    ]
    return PageInfo(number=1, width=595, height=842, engine="synthetic", lines=lines)


def test_an_amount_with_decimals_in_the_year_range_is_an_amount() -> None:
    page = _page([(100, [(40, "SYNTHETIC Total costs"), (330, "1 965,00")])])
    assert [f.value for f in find_fees([page])] == ["1965.00"]


def test_a_bare_year_stays_out() -> None:
    page = _page([(100, [(40, "SYNTHETIC Fee schedule valid since"), (330, "1.965")])])
    assert find_fees([page]) == []
