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
