"""Both ends of a printed cost range and both amounts around a slash are read (SC-5.57). SYNTHETIC rows."""

from __future__ import annotations

from decimal import Decimal

import pytest

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.numbers import find_numbers


def _row(y: float, *cells: tuple[float, str]) -> Line:
    return Line(1, [Cell(t, (x, y, x + 5.0 * len(t), y + 9)) for x, t in cells], "pdfplumber-text")


@pytest.mark.parametrize(
    ("label", "ranges", "want"),
    [
        ("Kosten insgesamt", ("556 - 735 EUR", "1.204 - 3.459 EUR"), ["556", "735", "1204", "3459"]),
        ("Łączne koszty", ("307 - 339", "824 – 1 406"), ["307", "339", "824", "1406"]),
        (
            "Totala kostnader i kr",
            ("2 004 - 3 991 kr", "6 070 -11 850 kr"),
            ["2004", "3991", "6070", "11850"],
        ),
    ],
)
def test_total_costs_range_keeps_its_low_end(label, ranges, want):
    lines = [
        _row(100, (60, "Kosten Costs"), (250, "1 Jahr"), (400, "6 Jahre")),
        _row(120, (60, label), (250, ranges[0]), (400, ranges[1])),
    ]
    facts = find_fees([PageInfo(1, 595, 842, "pdfplumber-text", lines)])
    assert [f.value for f in facts if f.field == "amount"] == want


def test_a_band_of_invested_money_is_still_no_fee():
    lines = [
        _row(100, (60, "Gebühr"), (400, "Depotgebühr")),
        _row(120, (60, "Vermögen"), (250, "100'000 - 500'000 CHF"), (400, "0.25%")),
    ]
    facts = find_fees([PageInfo(1, 595, 842, "pdfplumber-text", lines)])
    assert [f.value for f in facts] == ["0.25"]


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("Min./maks. 400/3.750 kr.", [("400", None), ("3750", None)]),
        ("460/259 CHF", [("460", "CHF"), ("259", "CHF")]),
        ("ale nie mniej niż 5 zł/1 EUR / zlecenie", [("5", "PLN"), ("1", "EUR")]),
        ("(min.57,90 USD)", [("57.90", "USD")]),
        # dates, years and fractions stay out
        ("per 31.12.2025", []),
        ("01/2025 EUR", []),
        ("2024/2025 CHF", []),
        ("1/2 EUR", []),
    ],
)
def test_two_amounts_around_a_slash_and_a_number_after_min(text, want):
    """SC-5.57: price lists print a minimum and maximum, or two currencies, around a slash."""
    got = find_numbers(text)
    assert [(str(n.value), n.currency) for n in got] == want
    assert all(n.priced for n in got)


def test_a_day_and_its_year_are_not_one_grouped_number() -> None:
    assert "31 201" not in [n.text for n in find_numbers("Aug 31 2016")]
    assert [n.value for n in find_numbers("fee 31 201 CHF")] == [Decimal("31201")]
