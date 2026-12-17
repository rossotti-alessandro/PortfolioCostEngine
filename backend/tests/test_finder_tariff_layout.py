"""Finder labels on price-list layouts: numbered headings, column bands, panels (SYNTHETIC data only)."""

from __future__ import annotations

from test_extraction_strategy import _page

from pce.extraction import finder


def _got(page) -> set[tuple[str, str]]:
    return {(f.value, f.label) for f in finder.find_fees([page])}


def test_section_number_is_not_a_fee_and_its_line_is_the_heading():
    """SYNTHETIC price list: "8.2 Custody conditions:" is a numbered heading. "8.2" is no amount, and the
    line is the section of the rows under it."""
    page = _page(
        [
            [("Account fees", 50)],
            [("Statement", 50), ("CHF 5", 300)],
            [("8.2 Custody conditions:", 50)],
            [("Up to 500'000", 50), ("0.50 %", 300)],
        ]
    )
    got = _got(page)
    assert "8.2" not in {v for v, _ in got}
    assert ("0.50", "8.2 Custody conditions: › Up to 500'000") in got
