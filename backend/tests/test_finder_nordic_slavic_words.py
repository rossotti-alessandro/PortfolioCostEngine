"""Fee words in Polish, Czech, Swedish and Danish: SYNTHETIC rows built in code, no real document.

A cost table in one of these languages names its rows with words the EN/DE/FR/IT list does not hold
("Opłaty bieżące", "Poplatek za vedení účtu", "Löpande kostnader", "Depotgebyr"): without them the finder
sees no fee word on the page and emits nothing.
"""

from __future__ import annotations

import pytest

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[tuple[float, list[tuple[float, str]]]]) -> PageInfo:
    """A SYNTHETIC page: ``(top, [(left, text), ...])`` per line, 8 pt high, 4.5 pt per character."""
    lines = [
        Line(page=1, cells=[Cell(t, (x, y, x + 4.5 * len(t), y + 8)) for x, t in cells], engine="synthetic")
        for y, cells in rows
    ]
    return PageInfo(number=1, width=595, height=842, engine="synthetic", lines=lines)


@pytest.mark.parametrize(
    ("label", "value", "want"),
    [
        ("SYNTHETIC Opłaty bieżące związane z usługą", "3,00%", "3.00"),
        ("SYNTHETIC Prowizja maklerska od zlecenia", "0,30%", "0.30"),
        ("SYNTHETIC Poplatek za vedení účtu", "0,05 %", "0.05"),
        ("SYNTHETIC Náklady na správu", "1,20 %", "1.20"),
        ("SYNTHETIC Löpande kostnader per år", "0,40 %", "0.40"),
        ("SYNTHETIC Förvaltningsavgift", "0,75 %", "0.75"),
        ("SYNTHETIC Gebyr for opbevaring", "0,10 %", "0.10"),
        ("SYNTHETIC Løbende omkostninger", "0,85 %", "0.85"),
    ],
)
def test_fee_row_in_each_language_is_found(label: str, value: str, want: str) -> None:
    page = _page([(100, [(40, label), (330, value)])])
    assert [f.value for f in find_fees([page])] == [want]


def test_a_row_without_a_fee_word_stays_out() -> None:
    page = _page([(100, [(40, "SYNTHETIC Liczba akcji w portfelu"), (330, "1,20 %")])])
    assert find_fees([page]) == []


def test_a_return_row_is_no_fee_but_the_cost_effect_on_it_is() -> None:
    page = _page(
        [
            (100, [(40, "SYNTHETIC Zwrot z inwestycji po uwzględnieniu kosztów"), (330, "14,07%")]),
            (120, [(40, "SYNTHETIC Wpływ kosztów na zwrot"), (330, "3,93%")]),
        ]
    )
    assert [f.value for f in find_fees([page])] == ["3.93"]


def test_the_example_investment_is_no_fee() -> None:
    page = _page(
        [(100, [(40, "SYNTHETIC Koszty podzielone przez wartość inwestycji, tj."), (330, "50 000,00")])]
    )
    assert find_fees([page]) == []


def test_a_factor_is_no_fee() -> None:
    page = _page([(100, [(40, "SYNTHETIC Brokerage fee of 0,30% multiplied by 1,2 per year")])])
    assert [f.value for f in find_fees([page])] == ["0.30"]
