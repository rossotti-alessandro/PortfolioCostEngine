"""SC-16.2: the public-dataset scorer counts exact numbers as a multiset and reads CORD amounts.

No data files."""

from __future__ import annotations

from decimal import Decimal

from pce.evaluation.public_bench import Score, _cord_amounts, numbers


def test_score_counts_each_printed_number_once_and_exactly() -> None:
    s = Score()
    gold = [Decimal("1804"), Decimal("1804"), Decimal("-35"), Decimal("2015")]
    read = [Decimal("1804"), Decimal("-35"), Decimal("1805")]  # one 1804 missed, 1805 is a misread
    s.add(gold, read, None)
    row = s.row()
    assert row["recall"] == 50.0  # 2 of 4
    assert row["precision"] == 66.7  # 2 of 3
    assert row["all_numbers_read"] == 0.0
    assert row["total_read"] is None


def test_gold_and_reading_share_one_parser() -> None:
    assert numbers("Total (1,234) 2015") == [Decimal("-1234"), Decimal("2015")]
    assert numbers("16.538") == [Decimal("16538")]  # thousands, as the app reads "1.250"


def test_cord_amounts_walk_nested_items() -> None:
    parse = {
        "menu": [{"nm": "A", "price": "60.000"}, {"nm": "B", "cnt": "2", "price": "12.000"}],
        "total": {"total_price": "72.000", "cashprice": "100.000"},
    }
    out: list[tuple[str, str]] = []
    _cord_amounts(parse, out)
    assert out == [("price", "60.000"), ("price", "12.000"), ("total_price", "72.000")]
