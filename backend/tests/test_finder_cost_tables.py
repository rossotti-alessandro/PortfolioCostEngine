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


def test_german_inducement_rows_are_fee_rows():
    """SYNTHETIC ex-post report: the inducement block names its rows "Zuwendungen", "Bestandsprovision"
    and "Vertriebsvergütung" and prints no other cost word. What the firm received from product providers
    is a cost the client bore inside the product."""
    page = _at(
        [
            (100, [("Zuwendungen", 30)]),
            (120, [("Summe der erhaltenen Zuwendungen", 30), ("1 260,57 EUR", 460)]),
            (132, [("Bestandsprovision", 30), ("665,65 EUR", 470)]),
            (144, [("Vertriebsvergütung", 30), ("594,92 EUR", 470)]),
        ]
    )
    got = {(v, lab.split(" › ")[-1]) for v, _, lab in _got(page)}
    assert ("1260.57", "Summe der erhaltenen Zuwendungen") in got
    assert ("665.65", "Bestandsprovision") in got
    assert ("594.92", "Vertriebsvergütung") in got


def test_english_accounting_provision_is_no_fee_word():
    """SYNTHETIC balance-sheet row: "Provision" alone is the English accounting word, not a commission."""
    page = _at(
        [(100, [("Balance sheet", 30)]), (120, [("Provision for litigation", 30), ("665,65 EUR", 470)])]
    )
    assert not _got(page)


def test_effect_on_return_row_of_a_cost_example_is_the_cost():
    """SYNTHETIC ex-ante example: the row "Effetto cumulativo del costo sul rendimento" (cost in the
    singular) and the row "Impatto sul rendimento (RIY) per anno" print what the costs take from the
    return. They are cost figures, not returns."""
    page = _at(
        [
            (100, [("Commissioni di negoziazione", 30)]),
            (120, [("3 mesi", 300), ("1 anno", 380)]),
            (136, [("Effetto cumulativo del costo sul rendimento", 30), ("17,1%", 300), ("4,3%", 380)]),
            (152, [("Impatto sul rendimento (RIY) per anno", 30), ("5,71%", 300), ("2,41%", 380)]),
            (168, [("Rendimento annuo", 30), ("7,0%", 300), ("7,0%", 380)]),
        ]
    )
    got = {(v, lab.split(" › ")[-1]) for v, _, lab in _got(page)}
    assert ("17.1", "Effetto cumulativo del costo sul rendimento | 3 mesi") in got
    assert ("2.41", "Impatto sul rendimento (RIY) per anno | 1 anno") in got
    assert not any(v == "7.0" for v, _ in got)  # the assumed return stays out


def test_wrapped_effect_on_return_header_heads_a_cost_column():
    """SYNTHETIC cost-over-time table: the last column is headed "Auswirkung auf" over "die Rendite". The
    cell right above the figures reads "die Rendite" alone; the whole header names the cost's effect."""
    page = _at(
        [
            (100, [("Gesamtkosten im Zeitablauf und Auswirkung auf die Rendite", 30)]),
            (120, [("Kosten des", 200), ("Auswirkung auf", 400)]),
            (129, [("Wertpapierkaufs", 200), ("die Rendite", 400)]),
            (140, [("- Im 1. Jahr", 30), ("0,48 EUR", 200), ("-0,04 %", 400)]),
            (150, [("- Im 2. Jahr", 30), ("1,44 EUR", 200), ("-0,06 %", 400)]),
        ]
    )
    got = {(v, f) for v, f, _ in _got(page)}
    assert {("-0.04", "rate_pct"), ("-0.06", "rate_pct")} <= got


def _styled(rows: list[tuple[float, float, bool, list[tuple[str, float]]]]) -> PageInfo:
    """A synthetic page with fonts: each row is (y, size, bold, [(text, x), ...])."""
    lines = [
        Line(
            1,
            [Cell(t, (x, y, x + 4 * len(t), y + size), size=size, bold=bold) for t, x in cells],
            "pdfplumber-text",
        )
        for y, size, bold, cells in rows
    ]
    return PageInfo(1, 595, 842, "pdfplumber-text", lines)


def test_order_data_of_the_section_above_are_no_column_headers():
    """SYNTHETIC ex-ante cost sheet: section I lists the order as "key: value" lines, section II the cost
    table. The order's values ("Sample share", "Purchase") stand over the cost columns and are no headers
    of them; the cost rows carry their numbered section and their sub-title."""
    page = _styled(
        [
            (100, 9, True, [("I) Order data", 34)]),
            (115, 7.5, False, [("Product:", 34), ("Sample share", 413)]),
            (126, 7.5, False, [("Type of trade:", 34), ("Purchase", 441), ("Commission", 520)]),
            (150, 9, True, [("II) Cost items and inducements", 34)]),
            (165, 7.5, True, [("Entry costs (one-off)", 34)]),
            (176, 7.5, False, [("Service costs", 166), ("75,60 EUR", 421), ("0,76 %", 537)]),
            (187, 7.5, False, [("Product costs", 166), ("0,00 EUR", 425), ("0,00 %", 537)]),
        ]
    )
    head = "II) Cost items and inducements › Entry costs (one-off)"
    assert _got(page) == {
        ("75.60", "amount", f"{head} › Service costs"),
        ("0.76", "rate_pct", f"{head} › Service costs"),
        ("0.00", "amount", f"{head} › Product costs"),
        ("0.00", "rate_pct", f"{head} › Product costs"),
    }


def test_numbered_list_item_in_body_type_is_no_enclosing_section():
    """SYNTHETIC price list: "a) Shares" is a list item set like the titles under it, not a larger section
    title, so the path of the rows below the next title stays as it was."""
    page = _styled(
        [
            (100, 8, False, [("a) Shares and bonds", 34)]),
            (112, 8, False, [("Brokerage fee", 34), ("0,50 %", 400)]),
            (130, 8, True, [("Custody fees", 34)]),
            (142, 8, False, [("Annual fee", 34), ("0,20 %", 400)]),
        ]
    )
    assert ("0.20", "rate_pct", "Custody fees › Annual fee") in _got(page)


def test_bare_figure_takes_percent_from_the_unit_printed_over_its_own_column():
    """SYNTHETIC cost illustration: amount and percent columns in pairs, the unit printed once in a row
    of units under the titles ("USD | % | USD | %"). A bare figure under "%" is a rate, one under the
    currency an amount."""
    page = _at(
        [
            (100, [("SYNTHETIC Costs over time", 40)]),
            (120, [("One-off charges", 200), ("Ongoing charges", 330)]),
            (135, [("USD", 200), ("%", 260), ("USD", 330), ("%", 390)]),
            (150, [("Year 1", 40), ("1,200", 195), ("0.80", 255), ("119,500", 325), ("2.39", 385)]),
            (165, [("Year 2", 40), ("1,200", 195), ("0.80", 255), ("119,500", 325), ("2.39", 385)]),
        ]
    )
    got = [(f.value, f.field) for f in finder.find_fees([page])]
    assert got == [("1200", "amount"), ("0.80", "rate_pct"), ("119500", "amount"), ("2.39", "rate_pct")] * 2


def test_percent_marker_on_an_upper_line_of_a_wrapped_column_title_types_the_column():
    """SYNTHETIC ex-ante sheet: "% of" over "Investment" and "Amount" over "(GBP)" under a period title.
    The marker is on the title's first line, which reads as a group title; it still types its column."""
    page = _at(
        [
            (100, [("SYNTHETIC Breakdown of costs", 40)]),
            (120, [("Initial Year", 200), ("Later Years", 330)]),
            (130, [("% of", 190), ("Amount", 250), ("% of", 320), ("Amount", 380)]),
            (139, [("Investment", 180), ("(GBP)", 252), ("Investment", 310), ("(GBP)", 382)]),
            (160, [("One-off costs", 40), ("5.50", 195), ("165.00", 250), ("0.00", 325), ("0.00", 385)]),
        ]
    )
    got = [(f.value, f.field) for f in finder.find_fees([page])]
    assert got == [("5.50", "rate_pct"), ("165.00", "amount"), ("0.00", "rate_pct"), ("0.00", "amount")]


def test_rate_printed_higher_in_a_price_column_is_no_unit_marker_for_an_amount_below():
    """SYNTHETIC price list: "0,40 % p. a." on one row and "80.–" two rows down in the same column. The
    rate is a value of its own row, not a unit printed over the column: the amount stays an amount."""
    page = _at(
        [
            (100, [("SYNTHETIC Fees", 40), ("Advice Comfort", 300)]),
            (120, [("Advisory fee", 40), ("0,40 % p. a.", 300)]),
            (135, [("Minimum advisory fee per quarter", 40), ("CHF 250.–", 300)]),
            (150, [("Securities transactions", 40), ("CHF", 300), ("80.–", 330)]),
        ]
    )
    got = {f.value: f.field for f in finder.find_fees([page])}
    assert got["80"] == "amount"
    assert got["0.40"] == "rate_pct"


def test_negative_debits_on_a_statement_row_are_not_a_band_range():
    """SYNTHETIC cash report: fees are debits, "-87,071.73 | -11.66 | -87,060.07". The minus sign of the
    next figure is no range dash, so two large debits on one row are values, not a band's two ends."""
    page = _at(
        [
            (100, [("SYNTHETIC Cash report", 40), ("Total", 300), ("Securities", 400), ("Commodities", 500)]),
            (120, [("Commissions", 40), ("-87,071.73", 300), ("-11.66", 400), ("-87,060.07", 500)]),
        ]
    )
    assert [f.value for f in finder.find_fees([page])] == ["-87071.73", "-11.66", "-87060.07"]
    band = _at([(100, [("SYNTHETIC custody fee 500'000 - 1'000'000", 40), ("0,20 %", 400)])])
    assert [f.value for f in finder.find_fees([band])] == ["0.20"]
