"""Percent fees printed without "%", and rates in per mille or basis points (SC-5.60). SYNTHETIC rows."""

from __future__ import annotations

from decimal import Decimal

import pytest

from pce.evaluation.metrics import gold_decimal
from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, *cells: tuple[float, str]) -> Line:
    """One printed line; each text ends at its x, like a right-aligned column."""
    return Line(1, [Cell(t, (x - 5.0 * len(t), y, x, y + 9)) for x, t in cells], "pdfplumber-text")


def _facts(*lines: Line) -> list[tuple[str, str]]:
    facts = find_fees([PageInfo(1, 595, 842, "pdfplumber-text", list(lines))])
    return [(f.field, f.value or "") for f in facts]


def _table(title: str, *header: tuple[float, str]) -> list[Line]:
    rows = [
        ("Sample Fund A", "0.73", "1.01"),
        ("Sample Fund B", "0.76", "1.07"),
        ("Sample Fund C", "0.80", "1.03"),
    ]
    body = [_row(140 + 20 * k, (150, a), (300, b), (420, c)) for k, (a, b, c) in enumerate(rows)]
    return [_row(80, (300, title)), _row(110, (150, "Fund"), *header), *body]


def test_a_table_titled_by_a_yearly_charge_holds_percent_figures():
    got = _facts(*_table("Annual Management Charge and Further Costs", (300, "Account"), (420, "Total cost")))
    assert got == [("rate_pct", v) for v in ("0.73", "1.01", "0.76", "1.07", "0.80", "1.03")]


def test_only_the_column_headed_by_the_charge_is_a_rate():
    got = _facts(*_table("Costs of the account", (300, "Ongoing Charge"), (420, "Dealing fee")))
    assert [f for f, _ in got] == ["rate_pct", "amount"] * 3


def test_a_currency_in_the_header_keeps_the_amounts():
    got = _facts(*_table("Costs of the account", (300, "Ongoing Charge £"), (420, "Dealing fee")))
    assert {f for f, _ in got} == {"amount"}


@pytest.mark.parametrize(
    ("printed", "percent"), [("0,45 ‰", "0.045"), ("2 per mille", "0.2"), ("25 bp", "0.25")]
)
def test_per_mille_and_basis_points_are_stated_in_percent(printed: str, percent: str):
    assert _facts(_row(80, (200, "Depotgebühr")), _row(100, (150, "Verwahrung"), (420, printed))) == [
        ("rate_pct", percent)
    ]
    assert gold_decimal(printed) == Decimal(percent)


def test_the_value_and_tax_of_a_trade_are_no_fees():
    got = _facts(
        _row(80, (200, "Gebühren und Abrechnung")),
        _row(100, (150, "Kurswert:"), (420, "5.000,00 EUR")),
        _row(120, (150, "KESt aus Neubestand:"), (420, "-82,50 EUR")),
        _row(140, (150, "Ordergebühr:"), (420, "9,95 EUR")),
    )
    assert got == [("amount", "9.95")]
