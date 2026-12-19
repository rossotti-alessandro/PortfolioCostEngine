"""Finder on price lists with the unit in its own cell: "0.30 | %", "min. | 12 | DKK" (SYNTHETIC data)."""

from __future__ import annotations

from test_finder_grid_cells import _at

from pce.extraction import finder
from pce.extraction.numbers import find_numbers


def _facts(page) -> set[tuple[str, str, str | None]]:
    return {(f.value, f.field, f.currency) for f in finder.find_fees([page])}


def test_unit_in_the_next_cell_belongs_to_the_number():
    """SYNTHETIC price list: the rate's "%" and the minimum's currency are printed in their own columns.
    "0.30 | %" is a rate, "12 | SEK" an amount in that currency; the unit cells are not label text."""
    page = _at(
        [
            (50, [("SYNTHETIC commission per exchange", 50)]),
            (
                70,
                [
                    ("Northern Exchange", 50),
                    ("0.30", 300),
                    ("%", 330),
                    ("min.", 440),
                    ("12", 490),
                    ("SEK", 510),
                ],
            ),
            (
                90,
                [
                    ("Southern Exchange", 50),
                    ("0.06", 300),
                    ("%", 330),
                    ("min.", 440),
                    ("3", 495),
                    ("EUR", 510),
                ],
            ),
        ]
    )
    facts = finder.find_fees([page])
    got = {(f.value, f.field, f.currency) for f in facts}
    assert {("0.30", "rate_pct", None), ("0.06", "rate_pct", None)} <= got
    assert {("12", "amount", "SEK"), ("3", "amount", "EUR")} <= got
    assert all("SEK" not in f.label and "EUR" not in f.label for f in facts)
    low = next(f for f in facts if f.value == "12")
    assert "Northern Exchange" in low.label and "min." in low.label


def test_price_per_share_with_the_unit_cell_is_an_amount():
    """SYNTHETIC price list: "0.01 | USD/Share" is an amount in USD; the row's "min. | 1 | USD" too."""
    page = _at(
        [
            (50, [("SYNTHETIC commission per exchange", 50)]),
            (
                70,
                [
                    ("Western Exchange", 50),
                    ("0.01", 300),
                    ("USD/Share", 370),
                    ("min.", 440),
                    ("1", 495),
                    ("USD", 510),
                ],
            ),
        ]
    )
    assert {("0.01", "amount", "USD"), ("1", "amount", "USD")} <= _facts(page)


def test_a_word_cell_after_a_number_is_not_a_unit():
    """SYNTHETIC: a count beside a text column is not an amount ("3 | Transfers")."""
    page = _at(
        [
            (50, [("SYNTHETIC fees", 50)]),
            (70, [("Free transactions", 50), ("3", 300), ("Transfers", 330)]),
        ]
    )
    assert _facts(page) == set()


def test_iso_currency_codes_are_read_in_capitals_only():
    """SYNTHETIC: "25 DKK", "CAD 4" carry their currency; a lower-case word is never a currency."""
    assert [(str(n.value), n.currency) for n in find_numbers("min. 25 DKK, CAD 4")] == [
        ("25", "DKK"),
        ("4", "CAD"),
    ]
    assert find_numbers("5 try")[0].currency is None
    assert find_numbers("2 cad")[0].currency is None


def test_the_limit_after_a_comparison_sign_is_not_a_fee():
    """SYNTHETIC: "Price < 1 CAD: 4 CAD" states the fee 4 CAD for prices under 1 CAD; the limit is no fee."""
    page = _at(
        [
            (50, [("SYNTHETIC commission per exchange", 50)]),
            (
                70,
                [
                    ("Eastern Exchange", 50),
                    ("Price < 1 CAD: 4 CAD,", 250),
                    ("min.", 440),
                    ("4", 495),
                    ("CAD", 510),
                ],
            ),
        ]
    )
    got = finder.find_fees([page])
    assert [f.value for f in got] == ["4", "4"]
    assert all(f.currency == "CAD" for f in got)


def test_two_amounts_of_one_currency_around_a_slash():
    """SYNTHETIC: "0.20% or CHF 120/180" states a rate and two minimums in CHF; a date stays a date."""
    got = [(str(n.value), n.unit, n.currency) for n in find_numbers("0.20% or CHF 120/180")]
    assert got == [("0.20", "%", None), ("120", "", "CHF"), ("180", "", "CHF")]
    assert find_numbers("valid from 31/12") == []
    assert find_numbers("EUR 12/2025") == []
    assert [str(n.value) for n in find_numbers("CHF 31/12/2025")] == []


def test_basis_points_written_out_are_a_unit():
    """SYNTHETIC: "0.12% (12 basis points)" states the rate twice; the unit in words, in four languages."""
    got = [(str(n.value), n.unit) for n in find_numbers("fee of 0.12% (12 basis points) of the assets")]
    assert got == [("0.12", "%"), ("12", "bp")]
    for text in ("25 Basispunkte", "10 points de base", "15 punti base"):
        assert [n.unit for n in find_numbers(text)] == ["bp"]
    assert find_numbers("12 points")[0].unit == ""


def test_minimum_and_maximum_in_brackets_in_the_row_label_are_prices():
    """SYNTHETIC price list: "(mind. 12.50 p.Q. / max. 125 p.Q.)" in the label states two prices; "loss"
    inside "verschlossene" (sealed) does not make the row a gain-and-loss row."""
    page = _at(
        [
            (50, [("SYNTHETIC Zuschläge", 50)]),
            (70, [("Policen, verschlossene Umschläge", 50), ("7.50 pro Quartal und Stück", 400)]),
            (90, [("Steuerauszug Ausland (mind. 12.50 p.Q. / max. 125 p.Q.)", 50), ("0,03 %", 400)]),
        ]
    )
    facts = finder.find_fees([page])
    got = {(f.value, f.field) for f in facts}
    assert got == {("7.50", "amount"), ("12.50", "amount"), ("125", "amount"), ("0.03", "rate_pct")}
    assert next(f for f in facts if f.value == "0.03").label.endswith("Steuerauszug Ausland (mind.")


def test_units_written_as_words_are_read_and_the_base_amount_is_no_fee() -> None:
    """SYNTHETIC Italian information sheet: "3 centesimi ogni 100 Euro di valore nominale" is a price of
    3 cents; the 100 Euro after "ogni" is the base it is charged on, never a fee. "2 per mille" is 2 ‰."""
    cents, base = find_numbers("3 centesimi ogni 100 Euro di valore nominale")
    assert (str(cents.value), cents.unit, cents.is_rate) == ("3", "ct", False)
    assert (str(base.value), base.currency) == ("100", "EUR")
    (mille,) = find_numbers("attualmente pari al 2 per mille annuo")
    assert (str(mille.value), mille.unit) == ("2", "‰")
    assert [n.unit for n in find_numbers("100 centri di costo")] == [""]

    page = _at(
        [
            (
                100,
                [
                    ("Commissione massima di sottoscrizione BOT", 50),
                    ("3 centesimi ogni 100 Euro nominali", 330),
                ],
            )
        ]
    )
    facts = finder.find_fees([page])
    assert [(f.value, f.field, f.extra["unit"]) for f in facts] == [("3", "amount", "ct")]
