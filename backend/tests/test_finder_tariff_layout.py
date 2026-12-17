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


def test_left_aligned_title_owns_right_aligned_figures_and_stacked_titles_join():
    """SYNTHETIC price list: figures are right-aligned and do not overlap their left-aligned two-line
    column titles; the title whose band holds the figure is its header, both lines of it."""
    page = _page(
        [
            [("Futures commission", 50)],
            [("Contracts", 140), ("Price in GBP", 220), ("Options value", 390)],
            [("number", 140), ("per contract", 220), ("traded", 390)],
            [("up to", 50), ("10", 205), ("38.00", 290)],
        ]
    )
    assert ("38.00", "Futures commission › up to | Price in GBP per contract") in _got(page)
