"""Finder on grid cells and grid headers: ranges, bare prices, group titles (SYNTHETIC data only)."""

from __future__ import annotations

from test_extraction_strategy import _page

from pce.extraction import finder


def _got(page) -> set[tuple[str, str, str]]:
    return {(f.value, f.field, f.label) for f in finder.find_fees([page])}


def test_both_ends_of_a_range_under_a_percent_header_are_rates():
    """SYNTHETIC price list: "0 - 1" under "Commission in %" is a range of rates. Both ends are figures the
    document states, also the zero and the bare integer; the same cell under a header without a unit is
    not read."""
    page = _page(
        [
            [("Commissions received", 50)],
            [("Product category", 50), ("Commission in %", 300), ("Years", 450)],
            [("Money market funds", 50), ("0 - 0.4", 300), ("1 - 3", 450)],
            [("Bond funds", 50), ("0 - 1", 300), ("2 - 5", 450)],
        ]
    )
    got = _got(page)
    for value, row in (("0", "Money market funds"), ("0.4", "Money market funds"), ("0", "Bond funds")):
        assert (value, "rate_pct", f"Commissions received › {row} | Commission in %") in got
    assert ("1", "rate_pct", "Commissions received › Bond funds | Commission in %") in got
    assert not any("Years" in label for _, _, label in got)


def test_range_with_the_unit_on_one_end_shares_it():
    """SYNTHETIC cost table: "0.12 - 3.14%" prints the percent sign once for both ends, "USD 120 - 3,140"
    the currency. A number before a dash that is no range ("Class 2 - 0.50%") keeps its own reading."""
    page = _page(
        [
            [("Ongoing costs", 50)],
            [("Management fee", 50), ("0.12 - 3.14%", 300), ("USD 120 - 3,140", 400)],
            [("Class 2 - 0.50%", 50)],
        ]
    )
    facts = finder.find_fees([page])
    got = {(f.value, f.field, f.currency) for f in facts}
    assert {("0.12", "rate_pct", None), ("3.14", "rate_pct", None)} <= got
    assert {("120", "amount", "USD"), ("3140", "amount", "USD")} <= got
    assert ("2", "rate_pct", None) not in got
