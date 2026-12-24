"""A client statement's own columns are no fees (SC-5.58). SYNTHETIC rows."""

from __future__ import annotations

from pce.extraction.finder import find_fees
from pce.extraction.layout import Cell, Line, PageInfo


def _row(y: float, *cells: tuple[float, str]) -> Line:
    """One printed line; each text ends at its x, like a right-aligned column."""
    return Line(1, [Cell(t, (x - 5.0 * len(t), y, x, y + 9)) for x, t in cells], "pdfplumber-text")


def _values(*lines: Line) -> list[str]:
    facts = find_fees([PageInfo(1, 595, 842, "pdfplumber-text", list(lines))])
    return [f.value or "" for f in facts]


def test_the_running_balance_is_no_fee():
    got = _values(
        _row(80, (200, "Cash account and fees")),
        _row(100, (150, "Details"), (350, "Credit"), (420, "Debit"), (500, "Balance")),
        _row(120, (150, "Platform service fee"), (420, "£0.07"), (500, "£0.58")),
        _row(140, (150, "Platform service fee"), (420, "£0.06"), (500, "£0.52")),
    )
    assert got == ["0.07", "0.06"]


def test_quantity_price_and_value_of_a_holding_are_no_fees():
    got = _values(
        _row(80, (200, "Service charge statement")),
        _row(100, (150, "Fund charges paid"), (420, "£12.50")),
        _row(120, (150, "Name"), (350, "Quantity"), (420, "Price"), (500, "Value")),
        _row(140, (150, "Sample Fund A"), (350, "120.500"), (420, "£5.5302"), (500, "£666.39")),
        _row(160, (150, "Sample Fund B"), (350, "80.250"), (420, "£2.4580"), (500, "£197.25")),
        _row(180, (150, "Dealing fee"), (500, "£9.95")),
    )
    assert got == ["12.50", "9.95"]


def test_a_holdings_table_with_a_fee_column_and_a_price_list_keep_their_figures():
    holdings = _values(
        _row(100, (150, "Name"), (300, "Quantity"), (360, "Price"), (430, "Value"), (520, "Fee")),
        _row(120, (150, "Sample Fund A"), (430, "£666.39"), (520, "£3.10")),
    )
    prices = _values(
        _row(100, (150, "Leistung"), (420, "Preis")),
        _row(120, (150, "Depotgebühr"), (420, "CHF 50.00")),
    )
    assert "3.10" in holdings
    assert prices == ["50.00"]


def test_a_transactions_table_keeps_only_its_fee_column():
    got = _values(
        _row(80, (200, "Security transactions")),
        _row(100, (150, "Description"), (300, "Quantity"), (380, "Cost Basis"), (470, "Trading Fees")),
        _row(120, (150, "Sample Note"), (300, "1,000.00"), (380, "(2,222.43)"), (470, "(5.35)")),
    )
    assert got == ["-5.35"]


def test_a_comment_printed_beside_the_header_does_not_hide_it():
    comment = "Here is what each of these columns tells you about the account"
    got = _values(
        _row(80, (200, "Service charge statement")),
        _row(100, (150, "Name"), (260, "Quantity"), (330, "Price"), (400, "Value"), (800, comment)),
        _row(120, (150, "Sample Fund A"), (260, "120.500"), (330, "£5.5302"), (400, "£666.39")),
    )
    assert got == []


def test_an_opening_balance_and_the_size_of_an_order_are_no_fees():
    got = _values(
        _row(80, (200, "Card activity and fees")),
        _row(100, (150, "Opening balance"), (420, "1,204.10")),
        _row(120, (150, "Card fee"), (420, "12.50")),
        _row(160, (300, "Entgelt mindestens (bis 2.000 EUR Ordervolumen)"), (420, "9,90 EUR")),
    )
    assert got == ["12.50", "9.90"]


def test_a_trading_fee_explained_with_the_word_investments_is_a_fee():
    got = _values(
        _row(80, (400, "Account administration fees - you pay these fees each year"), (480, "$100.00")),
        _row(100, (400, "Trading fees when you buy investments"), (480, "$20.00")),
    )
    assert got == ["100.00", "20.00"]


def test_a_rate_inside_a_row_label_takes_no_title_from_the_row_above():
    lines = [
        _row(80, (200, "Fees and commissions charged")),
        _row(100, (165, "Swiss federal stamp duty"), (500, "424.72")),
        _row(116, (125, "VAT 8.1% on fees"), (500, "1'030.44")),
    ]
    facts = find_fees([PageInfo(1, 595, 842, "pdfplumber-text", lines)])
    rate = next(f for f in facts if f.value == "8.1")
    assert "VAT" in rate.label
    assert "stamp duty" not in rate.label


def test_the_worth_of_a_holding_is_no_fee_and_the_base_of_a_rate_is_no_column():
    summary = _values(
        _row(80, (200, "Deferred sales charges may apply")),
        _row(100, (150, "Asset Class"), (380, "Allocation (%)"), (500, "Market Value ($)")),
        _row(120, (150, "Mutual Funds"), (380, "28.30"), (500, "13,543.52")),
    )
    prices = _values(
        _row(100, (150, "Custody fees"), (400, "0.40 %")),
        _row(110, (150, "Charged yearly"), (400, "of market value")),
        _row(120, (150, "Metals and coins"), (400, "0.35 %")),
    )
    assert summary == []
    assert prices == ["0.40", "0.35"]


def test_sums_per_period_are_fees_only_on_a_row_that_names_one():
    got = _values(
        _row(80, (200, "Account summary")),
        _row(100, (380, "This Period"), (500, "Year-to-Date")),
        _row(120, (150, "Withdrawals"), (380, "6,696.44"), (500, "63,478.50")),
        _row(140, (150, "Fees and charges"), (380, "12.50"), (500, "37.50")),
        _row(160, (150, "Margin interest"), (380, "201.26"), (500, "9,856.49")),
    )
    assert got == ["12.50", "37.50"]


def test_a_table_of_periods_titled_as_fees_keeps_its_rows():
    got = _values(
        _row(80, (200, "Fees and charges you paid")),
        _row(100, (380, "This period ($)"), (500, "Year to date ($)")),
        _row(120, (150, "Account administration"), (380, "10.40"), (500, "31.20")),
    )
    assert got == ["10.40", "31.20"]


def test_a_dated_movement_is_a_fee_only_when_its_own_label_names_one():
    got = _values(
        _row(80, (200, "Dividends and charges")),
        _row(85, (200, "Sample account")),
        _row(90, (200, "Page one")),
        _row(95, (200, "Activity")),
        _row(98, (200, "All accounts")),
        _row(
            100,
            (60, "Date"),
            (200, "Security"),
            (270, "Amount"),
            (350, "Date"),
            (480, "Security"),
            (560, "Amount"),
        ),
        _row(120, (200, "Sample Bond Fund"), (270, "190.00"), (480, "Management fees"), (560, "13.24")),
        _row(140, (100, "Sample Co"), (200, "Identifier: ABC")),
        _row(160, (200, "Sample Bond Fund"), (270, "42.00")),
    )
    assert got == ["13.24"]


def test_a_header_over_several_lines_is_read_as_one():
    got = _values(
        _row(80, (200, "Breakdown of instrument costs")),
        _row(100, (150, "Instrument"), (380, "Average value"), (500, "Charges as")),
        _row(110, (150, "name"), (380, "for the period"), (500, "an amount")),
        _row(120, (150, "Sample Fund A"), (380, "£45,000.00"), (500, "£90.00")),
    )
    assert got == ["90.00"]


def test_a_lot_table_titled_by_cost_basis_and_gain_holds_no_fees():
    got = _values(
        _row(80, (200, "Service charge statement")),
        _row(100, (150, "Fund charges paid"), (420, "£12.50")),
        _row(
            120,
            (150, "Breakdown by lot"),
            (260, "Cost per share"),
            (350, "Cost Basis"),
            (430, "Gain/Loss"),
            (500, "Value"),
        ),
        _row(
            140,
            (150, "Purchase Date"),
            (260, "$41.67"),
            (350, "3,959.30"),
            (430, "-195.40"),
            (500, "3,763.90"),
        ),
    )
    assert got == ["12.50"]


def test_the_portfolio_value_beside_a_fee_column_is_no_fee():
    got = _values(
        _row(80, (200, "How much will the advice cost?")),
        _row(100, (90, "End of year"), (260, "Total Portfolio Value"), (500, "Annual Commission")),
        _row(120, (90, "Year one"), (260, "£201,000"), (500, "0.30%")),
        _row(140, (90, "Year two"), (260, "£206,000"), (500, "0.30%")),
    )
    assert got == ["0.30", "0.30"]


def test_a_title_that_names_worth_and_charges_keeps_its_figures():
    got = _values(
        _row(80, (200, "Product costs")),
        _row(100, (150, "Instrument"), (380, "Investment Amount Charges"), (500, "Total Costs")),
        _row(120, (150, "Sample Fund A"), (380, "0.67%"), (500, "0.86%")),
    )
    assert got == ["0.67", "0.86"]


def test_a_tax_table_with_a_cost_base_column_holds_no_fees():
    got = _values(
        _row(80, (300, "Distributions and dividends")),
        _row(100, (150, "Asset code"), (330, "Capital gains $"), (500, "Cost base increase $")),
        _row(120, (150, "Sample Fund A"), (330, "336.14"), (500, "47.51")),
        _row(140, (190, "T. Rowe Price Sample Fund"), (330, "12.81"), (500, "150.03")),
    )
    assert got == []


def test_an_entry_that_prints_an_amount_in_its_words_still_names_the_fee():
    got = _values(
        _row(80, (200, "Transaction detail")),
        _row(100, (90, "Trade date"), (300, "Description"), (500, "Principal amount")),
        _row(120, (90, "August 26"), (330, "Periodic Fee: Quarterly $250.00 (04/01 to"), (500, "-250.00")),
    )
    assert got == ["250.00", "-250.00"]
