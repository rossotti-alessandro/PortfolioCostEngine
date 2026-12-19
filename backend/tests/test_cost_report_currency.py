"""Cost reports keep the printed currency and skip worked examples (SC-5.33).

Found on a public ex-ante cost disclosure in the SC-9.14 wide run: "Custody Fee | EUR 500" in an annex
titled "Example of cumulative effect of costs and charges" became an observed CHF 500 custody fee.
"""

from __future__ import annotations

from decimal import Decimal as Dec

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import parse_cost_report


def _page(number: int, rows: list[list[str]]) -> PageInfo:
    lines = []
    for i, cells in enumerate(rows):
        y, x, built = 80.0 + i * 16, 40.0, []
        for text in cells:
            width = max(70.0, 6.5 * len(text))
            built.append(Cell(text, (x, y, x + width, y + 10)))
            x += width + 16
        lines.append(Line(number, built, "pdfplumber-text"))
    return PageInfo(number, 595.0, 842.0, "pdfplumber-text", lines)


def _observed(pages: list[PageInfo], currency: str | None = None) -> dict[str, tuple[Dec, str]]:
    prof = DocumentProfile(doc_type=DocType.COST_REPORT, type_score=3, currency=currency)
    return {
        f.label: (Dec(f.value), f.currency)
        for f in parse_cost_report(pages, prof)
        if f.kind == "fee_observed"
    }


def test_fee_keeps_the_currency_printed_with_it() -> None:
    pages = [_page(1, [["Custody fee", "EUR 500.00"], ["Advisory fee", "USD", "1'200.00"]])]
    assert _observed(pages, currency="CHF") == {
        "Custody fee": (Dec("500.00"), "EUR"),
        "Advisory fee": (Dec("1200.00"), "USD"),
    }


def test_rows_under_an_example_heading_are_not_observed_fees() -> None:
    pages = [
        _page(1, [["Account maintenance fee", "EUR 250.00"]]),
        _page(
            2,
            [
                ["ANNEX III – Example of cumulative effect of costs and charges"],
                ["Custody Fee", "EUR 500"],
                ["Account Closing Fee", "EUR 500"],
            ],
        ),
        _page(3, [["Advisory fee", "EUR 900.00"]]),  # the example ends with its page
    ]
    assert _observed(pages) == {
        "Account maintenance fee": (Dec("250.00"), "EUR"),
        "Advisory fee": (Dec("900.00"), "EUR"),
    }


def test_for_example_in_a_sentence_hides_nothing() -> None:
    sentence = (
        "Ongoing costs include, for example, the custody fee and the account fee charged in the period."
    )
    pages = [_page(1, [[sentence], ["Custody fee", "CHF 300.00"]])]
    assert _observed(pages) == {"Custody fee": (Dec("300.00"), "CHF")}
