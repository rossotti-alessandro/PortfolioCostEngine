"""Local currency signs printed after the amount: SYNTHETIC strings, no real document.

Polish and Czech price lists print "50 zł" and "200 Kč": without the sign a bare "200" looks like a count,
and the finder drops it.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.numbers import find_numbers


@pytest.mark.parametrize(
    ("text", "value", "currency"),
    [
        ("SYNTHETIC 200 Kč / ISIN", Decimal("200"), "CZK"),
        ("SYNTHETIC 48,40 Kč včetně DPH", Decimal("48.40"), "CZK"),
        ("SYNTHETIC 4.235 Kč", Decimal("4235"), "CZK"),
        ("SYNTHETIC koszt w wysokości 50 zł,", Decimal("50"), "PLN"),
        ("SYNTHETIC 1 500,00 zł", Decimal("1500.00"), "PLN"),
    ],
)
def test_local_sign_gives_the_currency(text: str, value: Decimal, currency: str) -> None:
    (n,) = find_numbers(text)
    assert (n.value, n.currency, n.unit) == (value, currency, "")


def test_a_bare_amount_with_the_sign_is_a_fee_value() -> None:
    line = Line(
        page=1,
        cells=[
            Cell("SYNTHETIC Poplatek za převod", (40, 100, 200, 108)),
            Cell("200 Kč", (400, 100, 430, 108)),
        ],
        engine="synthetic",
    )
    page = PageInfo(number=1, width=595, height=842, engine="synthetic", lines=[line])
    assert [(f.value, f.field) for f in find_fees([page])] == [("200", "amount")]


def test_a_bare_amount_before_the_krone_sign_is_money_without_a_currency() -> None:
    line = Line(
        page=1,
        cells=[
            Cell("SYNTHETIC Særskilt gebyr", (40, 100, 200, 108)),
            Cell("150 kr. pr. år", (400, 100, 460, 108)),
        ],
        engine="synthetic",
    )
    page = PageInfo(number=1, width=595, height=842, engine="synthetic", lines=[line])
    facts = find_fees([page])
    assert [(f.value, f.field) for f in facts] == [("150", "amount")]
    assert find_numbers("150 kr. pr. år")[0].currency is None  # SEK, DKK or NOK: not guessed
