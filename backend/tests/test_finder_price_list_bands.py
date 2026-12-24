"""Tier bands on price lists: both ends of a band are label, and the band column's title names what is
tiered (SYNTHETIC data only)."""

from __future__ import annotations

from test_extraction_strategy import _page

from pce.extraction import finder


def _scale():
    return _page(
        [
            [("SYNTHETIC Brokerage fees", 40)],
            [("Trades at home", 40), ("Trade value in CHF", 150), ("Rate", 300)],
            [("incl. listed funds", 40), ("Minimum", 150), ("CHF 80.00", 300)],
            [("1 to 25 000", 150), ("1.6%", 300)],
            [("25 001 to 50 000", 150), ("1.4%", 300)],
            [("50 001 to 100 000", 150), ("1.2%", 300)],
        ]
    )


def test_lower_end_of_a_band_written_with_a_word_is_no_amount():
    """SYNTHETIC scale: "25 001 to 50 000" is a band of trade values, both ends; neither is a fee."""
    values = {f.value for f in finder.find_fees([_scale()])}
    assert values == {"80.00", "1.6", "1.4", "1.2"}


def test_band_takes_the_title_of_its_own_column():
    """SYNTHETIC scale: the band sits in a column titled "Trade value in CHF"; the label of each rate says
    what is tiered. A row whose label is no band of amounts ("Minimum") is unchanged."""
    by_value = {f.value: f.label for f in finder.find_fees([_scale()])}
    assert by_value["1.4"].endswith("› Trade value in CHF › 25 001 to 50 000 | Rate")
    assert "Trade value" not in by_value["80.00"]


def test_sub_title_between_rows_shares_the_title_that_opens_the_block():
    """SYNTHETIC price list set without gaps: "Abroad" follows the rows under "Home"; both are parts of
    the block opened by that title, which is far from the page title."""
    rows = [
        [("SYNTHETIC Standard fees", 40)],
        [],
        [("Buying and selling shares", 40)],
        [("Home", 40)],
        [("Vienna", 40), ("1.10% of value, min. EUR 36.00", 300)],
        [("Abroad", 40)],
        [("Frankfurt", 40), ("1.45% of value, min. EUR 40.00", 300)],
    ]
    page = _page(rows)  # the empty row is a blank line under the page title
    by_value = {f.value: f.label for f in finder.find_fees([page])}
    assert "Buying and selling shares › Abroad › Frankfurt" in by_value["1.45"]
    assert "Home › Vienna" in by_value["1.10"]


def test_column_titled_in_percent_in_words_types_bare_numbers_as_rates():
    """SYNTHETIC price list: the column title says "in Prozent"; the bare numbers under it are rates."""
    page = _page(
        [
            [("SYNTHETIC Transaktionsgebühren für Fonds", 40)],
            [("Fondsart", 40), ("in Prozent", 300)],
            [("Geldmarktfonds", 40), ("1,00", 300)],
            [("Aktienfonds", 40), ("5,00", 300)],
        ]
    )
    assert {(f.value, f.field) for f in finder.find_fees([page])} == {
        ("1.00", "rate_pct"),
        ("5.00", "rate_pct"),
    }
