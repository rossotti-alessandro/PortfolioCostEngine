"""SC-17.2: a KID becomes gold only when its own amounts agree with its rates and add up to its total.

Lines are SYNTHETIC, shaped like the PRIIPs "costs over time" and "composition of costs" tables.
"""

from __future__ import annotations

from decimal import Decimal

from pce.evaluation.kid_gold import dec, draft_lines, judge

KID = [
    "SYNTHETIC KID LU0000000000",
    "10,000 USD is invested.",
    "Total costs 761 USD 2,416 USD",
    "Entry costs 5.00% of the amount you pay in. up to 500 USD",
    "Exit costs We do not charge an exit fee. 0 USD",
    "1.93% of the value of your investment per year. This is an estimate",
    "Management fees and other",
    "administrative or operating costs 193 USD",
    "Transaction costs 0.68% of the value of your investment per year. 68 USD",
    "Performance fees There is no performance fee for this product. 0 USD",
]


def test_amounts_and_rates_that_agree_are_gold() -> None:
    g = draft_lines("kid-synthetic-lu0000000000.pdf", KID)
    assert g.status == "gold", g.reason
    assert g.invest == Decimal("10000") and g.total_1y == Decimal("761")
    assert g.rate("ongoing") == Decimal("1.93") and g.rate("transaction") == Decimal("0.68")


def test_a_total_that_does_not_add_up_is_not_gold() -> None:
    bad = [ln.replace("761 USD", "861 USD") for ln in KID]
    g = draft_lines("kid-synthetic.pdf", bad)
    assert g.status == "not_gold" and "add to 761" in g.reason


def test_a_rate_that_does_not_fit_its_amount_is_not_gold() -> None:
    bad = [ln.replace("0.68%", "6.8%") for ln in KID]
    assert draft_lines("kid-synthetic.pdf", bad).status == "not_gold"


def test_scoring_is_exact() -> None:
    g = draft_lines("kid-synthetic.pdf", KID)
    assert judge(g, "ongoing", Decimal("1.93")) == "correct"
    assert judge(g, "ongoing", Decimal("1.9")) == "wrong"
    assert judge(g, "ongoing", None) == "missed"


def test_amount_formats() -> None:
    assert dec("10,000") == dec("10 000") == dec("10.000") == Decimal("10000")
    assert dec("170,88") == Decimal("170.88") and dec("1.234,50") == Decimal("1234.50")
