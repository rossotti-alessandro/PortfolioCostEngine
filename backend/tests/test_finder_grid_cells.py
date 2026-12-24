"""Finder on grid cells and grid headers: ranges, bare prices, group titles (SYNTHETIC data only)."""

from __future__ import annotations

from test_extraction_strategy import _page

from pce.extraction import finder
from pce.extraction.layout import Cell, Line, PageInfo


def _at(rows: list[tuple[float, list[tuple[str, float]]]], size: float = 8) -> PageInfo:
    """A synthetic page from (y, [(text, x), ...]) rows: for tables whose rows are not evenly spaced."""
    lines = [
        Line(1, [Cell(t, (x, y, x + 5 * len(t), y + size)) for t, x in row], "pdfplumber-text")
        for y, row in rows
    ]
    return PageInfo(1, 595, 842, "pdfplumber-text", lines)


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


def test_more_lines_of_a_value_cell_are_not_the_header_of_the_rows_below():
    """SYNTHETIC cost illustration: a value cell wraps ("0.50% per" / "annum") or opens with a qualifier
    on the row's first line ("Up to" / "0.30%"). Those lines belong to the cell; the column header of the
    rows around them is still the one at the top of the table."""
    page = _at(
        [
            (100, [("Charge type", 50), ("Share of investment", 150), ("Cash amount", 300)]),
            (120, [("Custody fee", 50), ("0.50% per", 150), ("USD 500 per", 300)]),
            (130, [("annum", 150), ("annum", 300)]),
            (150, [("Incidental costs", 50), ("0.40%", 150), ("USD 400", 300)]),
            (170, [("Brokerage", 50), ("Up to", 150), ("USD 300", 300)]),
            (180, [("charge", 50), ("0.30%", 150)]),
        ]
    )
    got = _got(page)
    assert ("0.40", "rate_pct", "Incidental costs | Share of investment") in got
    assert ("400", "amount", "Incidental costs | Cash amount") in got
    assert ("0.30", "rate_pct", "Brokerage charge | Share of investment") in got


def _mandate_table() -> PageInfo:
    """SYNTHETIC mandate cost table: the header repeats a footnote mark, and one row prints a sentence
    across both value columns instead of figures."""
    return _at(
        [
            (88, [("Line Alpha Profile 5", 230)]),
            (100, [("In % (yearly) max", 296), ("In Euro (3)", 475)]),
            (112, [("Fixed charges (3)", 47), ("0,003%", 331), ("29,52", 483)]),
            (124, [("Management fee", 47), ("1,15%", 333), ("11.500,00", 475)]),
            (136, [("Foreign currency versus euro", 47), ("0,02%", 333), ("180,00", 481)]),
            (148, [("See the annex on the conditions of the management service", 274)]),
            (153, [("Performance fee", 47)]),
            (158, [("for details", 389)]),
            (170, [("Total costs (2)", 47), ("1,41%", 333), ("14.109,52", 475)]),
        ]
    )


def test_footnote_mark_after_a_currency_word_is_no_amount():
    """SYNTHETIC: "In Euro (3)" is a column title with a footnote mark, not minus three euros; the
    figures under it keep it as their header."""
    got = _got(_mandate_table())
    assert "-3" not in {v for v, _, _ in got}
    assert ("29.52", "amount", "Line Alpha Profile 5 › Fixed charges (3) | In Euro (3)") in got


def test_sentence_across_the_value_columns_is_a_row_not_a_header_or_a_title():
    """SYNTHETIC: a row whose "value" is a sentence printed across the value columns, its label at
    mid-height beside it. The rows below keep the table's column headers and its title."""
    got = _got(_mandate_table())
    assert ("1.41", "rate_pct", "Line Alpha Profile 5 › Total costs (2) | In % (yearly) max") in got
    assert ("14109.52", "amount", "Line Alpha Profile 5 › Total costs (2) | In Euro (3)") in got


def test_row_between_two_fee_rows_of_a_cost_table_is_a_fee_row():
    """SYNTHETIC: "Foreign currency versus euro" names no fee, and neither does the table's title. The
    rows right above and below it in the same columns do, so it is a line of the same cost table."""
    got = _got(_mandate_table())
    label = "Line Alpha Profile 5 › Foreign currency versus euro"
    assert ("0.02", "rate_pct", f"{label} | In % (yearly) max") in got
    assert ("180.00", "amount", f"{label} | In Euro (3)") in got


def test_numbered_title_in_two_cells_is_the_section_of_its_table():
    """SYNTHETIC cost illustration: the section title is printed after its number in a cell of its own
    ("ii)" then the title), and is longer than a plain title may be. It still heads the table under it."""
    title = "First year - breakdown of service and product costs based on an investment"
    page = _at(
        [
            (60, [("ii)", 36), (title, 64)]),
            (100, [("Charge type", 67), ("Share of investment", 133), ("Cash amount", 320)]),
            (120, [("Advisory fee", 67), ("1.50%", 133), ("USD 1,500", 320)]),
        ]
    )
    assert ("1.50", "rate_pct", f"ii) {title} › Advisory fee | Share of investment") in _got(page)


def test_group_titles_over_value_pairs_skip_the_title_of_the_label_column():
    """SYNTHETIC cash-flow table: five group titles over "Amount | % Term" pairs, two of them wrapped over
    several lines, beside the title of the row-label column ("Time / Period"), which has no sub-header
    under it. Each pair takes the group title printed over it, not a lower line of a wrapped neighbour."""
    pair = [(t, x + dx) for x in (96, 197, 288, 375, 463) for t, dx in (("Amount", 0), ("% Term", 49))]
    figures = ["£8,000", "8.00%", "£1,000", "1.00%", "£500", "0.5%", "£8,500", "8.50%", "£10", "0.01%"]
    page = _at(
        [
            (60, [("Effects of charges", 39)]),
            (
                100,
                [
                    ("Time", 39),
                    ("Cash Flow", 96),
                    ("Notional", 197),
                    ("Custody Fee", 288),
                    ("Coupon", 375),
                    ("Loss of", 463),
                ],
            ),
            (110, [("Period", 39), ("(negative: you", 96), ("Principal", 463)]),
            (120, [("pay/positive:", 96), ("(downside risk)", 463)]),
            (130, [("you receive)", 96)]),
            (146, pair),
            (162, [("Year 1", 39), *((t, x) for t, (_, x) in zip(figures, pair, strict=True))]),
        ]
    )
    got = _got(page)
    assert ("500", "amount", "Effects of charges › Year 1 | Custody Fee Amount") in got
    assert ("0.5", "rate_pct", "Effects of charges › Year 1 | Custody Fee % Term") in got


def test_bare_prices_in_a_grid_that_prints_free_cells_are_amounts():
    """SYNTHETIC card price grid without a currency: bare integers under the card names. The grid prints
    "Free" where a card costs nothing, so its other cells are prices: on the rows with a free cell, and on
    a row whose column prints one further down. A grid of bare numbers without any such cell stays unread."""
    page = _at(
        [
            (100, [("Card fees", 44)]),
            (120, [("SILVER", 175), ("GOLD", 295), ("PLATINUM", 380), ("PREPAID", 480)]),
            (140, [("Annual fee", 48), ("100", 206), ("200", 301), ("500", 398), ("150", 494)]),
            (160, [("Partner card", 48), ("50", 209), ("100", 301), ("Free", 393), ("Not applicable", 469)]),
            (180, [("Replacement card", 48), ("20", 209), ("20", 304), ("Free", 393), ("20", 497)]),
            (260, [("Fee statistics", 44)]),
            (280, [("Cards issued", 48), ("120", 206), ("340", 301), ("560", 398), ("150", 494)]),
        ]
    )
    got = _got(page)
    assert ("100", "amount", "Card fees › Annual fee | SILVER") in got
    assert ("500", "amount", "Card fees › Annual fee | PLATINUM") in got
    assert ("50", "amount", "Card fees › Partner card | SILVER") in got
    # "Not applicable" on the row above stands where a price would be: it is not the column's header
    assert any(v == "20" and "Replacement card" in lab and lab.endswith("| PREPAID") for v, _, lab in got)
    assert not any("Cards issued" in label for _, _, label in got)


def test_group_title_split_by_the_reader_and_an_amount_in_the_label_column_title():
    """SYNTHETIC mandate table: group titles over "% | amount" pairs. The title of the row-label column
    prints the example amount on a line of its own ("(500.000 euro)"), and the last group title reaches
    the reader as two cells a hair apart ("TOTAL COSTS" "EX-ANTE4"). Neither breaks the header: every
    pair takes its group title."""
    subs = [(t, x + dx) for x in (153, 252, 350, 442) for t, dx in (("%", 0), ("amount", 33))]
    figures = ["1,70%", "8.500,00 €", "0,67%", "3.349,55 €", "0,00%", "10,00 €", "2,37%", "11.859,55 €"]
    page = _at(
        [
            (300, [("Costs by line", 55)]),
            (324, [("Fee for", 159), ("Fee for", 253)]),
            (328, [("Custody cost", 345), ("TOTAL COSTS", 431), ("EX-ANTE4", 488)]),
            (333, [("Mandate line", 71), ("managing", 163), ("trading", 257)]),
            (343, [("(500.000 euro)", 75)]),
            (357, subs),
            (377, [("Flexible Dynamic", 60), *((t, x) for t, (_, x) in zip(figures, subs, strict=True))]),
        ]
    )
    got = _got(page)
    assert ("11859.55", "amount", "Costs by line › Flexible Dynamic | TOTAL COSTS EX-ANTE4 amount") in got
    assert ("8500.00", "amount", "Costs by line › Flexible Dynamic | Fee for managing amount") in got
    assert ("0.67", "rate_pct", "Costs by line › Flexible Dynamic | Fee for trading %") in got
