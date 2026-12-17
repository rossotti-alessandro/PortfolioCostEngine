"""Finder labels on cost-disclosure and insurance cost tables (SYNTHETIC data only)."""

from __future__ import annotations

from pce.extraction import finder
from pce.extraction.layout import Cell, Line, PageInfo


def _at(rows: list[tuple[float, list[tuple[str, float]]]], size: float = 8) -> PageInfo:
    """A synthetic page: each row is (y, [(text, x), ...])."""
    lines = [
        Line(1, [Cell(t, (x, y, x + 5 * len(t), y + size)) for t, x in cells], "pdfplumber-text")
        for y, cells in rows
    ]
    return PageInfo(1, 595, 842, "pdfplumber-text", lines)


def _got(page: PageInfo) -> set[tuple[str, str, str]]:
    return {(f.value, f.field, f.label) for f in finder.find_fees([page])}


def test_centred_group_title_heads_its_pair_of_sub_columns():
    """SYNTHETIC cost-over-time table: "1 year | 2 years" are centred over pairs "in EUR | in %". A group
    title overlaps neither sub-column, but two titles over four sub-headers is a regular grid: each title
    heads the next two columns."""
    page = _at(
        [
            (100, [("Effect of costs on the return per year", 30)]),
            (120, [("1 year", 168), ("2 years", 251)]),
            (136, [("in EUR", 142), ("in %", 187), ("in EUR", 226), ("in %", 271)]),
            (152, [("Service costs", 40), ("628,50", 143), ("6,29", 189), ("28,50", 229), ("0,29", 273)]),
        ]
    )
    got = _got(page)
    head = "Effect of costs on the return per year › Service costs"
    assert ("628.50", "amount", f"{head} | 1 year in EUR") in got
    assert ("6.29", "rate_pct", f"{head} | 1 year in %") in got
    assert ("28.50", "amount", f"{head} | 2 years in EUR") in got
    assert ("0.29", "rate_pct", f"{head} | 2 years in %") in got


def test_group_titles_wrapped_at_different_heights_head_their_sub_columns():
    """SYNTHETIC cost summary: group titles wrap over two lines, a one-line title beside them sits at
    mid-height (its own text line). Stacked lines are one title; four titles over eight sub-headers."""
    page = _at(
        [
            (100, [("Summary of costs", 30)]),
            (120, [("Costs of the investment", 36), ("Payments from third", 190)]),
            (125, [("Total costs", 360)]),
            (130, [("service", 70), ("parties", 215)]),
            (
                146,
                [
                    ("in EUR", 47),
                    ("in %", 110),
                    ("in EUR", 200),
                    ("in %", 263),
                    ("in EUR", 353),
                    ("in %", 416),
                ],
            ),
            (
                162,
                [
                    ("842,50", 49),
                    ("8,43", 112),
                    ("250,00", 202),
                    ("2,50", 265),
                    ("1.092,50", 349),
                    ("10,93", 416),
                ],
            ),
        ]
    )
    got = _got(page)
    assert ("842.50", "amount", "Summary of costs › Costs of the investment service in EUR") in got
    assert ("2.50", "rate_pct", "Summary of costs › Payments from third parties in %") in got
    assert ("1092.50", "amount", "Summary of costs › Total costs in EUR") in got


def test_label_at_mid_height_of_a_currency_only_row_is_its_label_not_a_title():
    """SYNTHETIC price list: "EUR | 500.--" names no fee; its label is printed alone half a line lower
    (its own text line). That line labels the row and is not the section title of the rows below."""
    page = _at(
        [
            (80, [("Account fees", 40)]),
            (100, [("Legal fees", 40), ("EUR", 300), ("100.--", 330)]),
            (104, [("Per legal letter", 160)]),
            (122, [("EUR", 300), ("500.--", 330)]),
            (126, [("Per reminder letter", 160)]),
            (144, [("Postage fees", 40), ("EUR", 300), ("25.--", 330)]),
        ]
    )
    got = {(v, lab) for v, _, lab in _got(page)}
    assert ("500", "Account fees › Per reminder letter EUR") in got
    assert ("25", "Account fees › Postage fees EUR") in got


def test_centred_label_wrapped_around_its_values_is_one_label():
    """SYNTHETIC cost table: each row label is centred in its column and wrapped around the line of
    figures (one half above, one below, on their own text lines, different left edges). Both halves are
    the row's label, in reading order, and neither is the label of the next row."""
    page = _at(
        [
            (100, [("Effect of costs per year", 30)]),
            (120, [("Costs of the", 51)]),
            (125, [("70,00 EUR", 200), ("0,70 %", 300)]),
            (129, [("financial instrument", 31)]),
            (145, [("Third party", 53)]),
            (150, [("50,00 EUR", 200), ("0,50 %", 300)]),
            (154, [("payments", 61)]),
        ]
    )
    got = _got(page)
    assert ("70.00", "amount", "Effect of costs per year › Costs of the financial instrument") in got
    assert ("0.50", "rate_pct", "Effect of costs per year › Third party payments") in got


def test_label_lines_go_to_the_nearest_line_of_figures():
    """SYNTHETIC cost table in small print: every label is two tight lines around its line of figures,
    all at the same left edge with no gap between rows. A label line belongs to the nearest line of
    figures; the lines of the next row are not more of this label."""
    page = _at(
        [
            (100, [("Total costs", 30)]),
            (120, [("Costs for the assumed", 30)]),
            (124, [("320,70 EUR", 250)]),
            (129, [("holding period in EUR", 30)]),
            (138, [("Average costs for the", 30)]),
            (142, [("64,14 EUR", 250)]),
            (147, [("holding period per year", 30)]),
        ]
    )
    got = _got(page)
    assert ("320.70", "amount", "Total costs › Costs for the assumed holding period in EUR") in got
    assert ("64.14", "amount", "Total costs › Average costs for the holding period per year") in got


def test_column_header_is_found_above_a_tall_column_of_figures():
    """SYNTHETIC cost table with 24 rows: the column header is more than 20 text lines above the last
    row. Rows of the column itself do not count against the distance to its header."""
    rows = [(100, [("Costs per year", 30)]), (112, [("Year", 40), ("Balanced strategy", 300)])]
    rows += [(124 + 12 * n, [(f"Costs in year {n + 1}", 40), (f"{n + 1},50 EUR", 300)]) for n in range(24)]
    got = _got(_at(rows))
    assert ("24.50", "amount", "Costs per year › Costs in year 24 | Balanced strategy") in got


def test_bare_zero_in_a_column_that_prints_money_on_other_rows_is_an_amount():
    """SYNTHETIC cost table without unit headers: the amount column prints "0" on rows without costs and
    "-131.16" on others. The printed zero is a stated amount of that column (missing is never zero, but a
    printed zero is a figure)."""
    page = _at(
        [
            (100, [("Service costs", 30)]),
            (116, [("One-off costs", 40), ("0", 259), ("0%", 301)]),
            (132, [("Transaction costs", 40), ("-131.16", 248), ("7.68%", 301)]),
        ]
    )
    got = _got(page)
    assert ("0", "amount", "Service costs › One-off costs") in got
    assert ("-131.16", "amount", "Service costs › Transaction costs") in got
