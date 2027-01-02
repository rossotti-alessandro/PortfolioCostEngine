"""The decimal mark of a page and of its document, and balances by fund (SC-5.96). SYNTHETIC."""

import re
from decimal import Decimal as D

import pytest

from pce.extraction import columns, holdings
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocumentProfile
from pce.extraction.parsers import _add_titled_holdings

WORD = re.compile(r"\S+")
COUPONS = ("BTPS 4.85 03/26/16", "BTPS 2.25 10/22/16", "BTPS 3.75 11/12/17", "BTPS 1.95 03/12/26")


def _page(rows: list[list[str]], number: int = 1) -> PageInfo:
    """Lines 12 points apart; names start at 40, figures end at 350 and 470."""
    lines = []
    for i, row in enumerate(rows):
        cells, top = [], 40 + 12.0 * i
        for x, text in zip((40, 350, 470), row, strict=False):
            left, right = (x, x + 5 * len(text)) if x == 40 else (x - 5 * len(text), x)
            words = [
                (m.start(), (left + 5 * m.start(), top, left + 5 * m.end(), top + 6))
                for m in WORD.finditer(text)
            ]
            cells.append(Cell(text, (left, top, right, top + 6), words))
        lines.append(Line(number, cells, "pdfplumber-text"))
    return PageInfo(number, 595, 842, "pdfplumber-text", lines)


def _rows(page: PageInfo) -> list[holdings.Row]:
    return [holdings._row(i, ln) for i, ln in enumerate(page.lines)]


@pytest.mark.parametrize(
    "large", [("1.200.000", "2.450.000", "3.100.000"), ("1.200,50", "2.450,10", "310.000,00")]
)
def test_large_amounts_decide_before_the_coupons_in_the_names(large: tuple[str, ...]) -> None:
    page = _page([[c, "500.000"] for c in COUPONS] + [["SYNTHETIC BOND", v] for v in large])
    assert holdings._decimal_mark(_rows(page)) == ","


def test_short_figures_decide_where_no_amount_is_large() -> None:
    page = _page([["SYNTHETIC FUND", v] for v in ("12.50", "7.25", "0.5")])
    assert holdings._decimal_mark(_rows(page)) == "."


def test_a_page_that_does_not_show_its_mark_is_read_with_that_of_the_document() -> None:
    first = _page(
        [["Titolo", "Quantità", "Controvalore"]] + [["ALFA SINTETICO", "1.000.000", "1.098.170"]] * 3
    )
    second = _page(
        [["Titolo", "Quantità", "Controvalore"]]
        + [
            [f"{n} SINTETICO", f"{i + 2}00.000", f"{i + 2}04.118"]
            for i, n in enumerate(("BETA", "GAMMA", "DELTA"))
        ],
        2,
    )
    assert holdings._decimal_mark(_rows(second)) is None
    layout = columns.Layout(columns=columns.find_columns(second), page=2)
    profile = DocumentProfile(doc_type="portfolio_statement", type_score=1)
    facts = _add_titled_holdings([first, second], profile, [], [layout])
    read = [D(f.value) for f in facts if f.evidence.page == 2]
    assert read == [D(204118), D(304118), D(404118)]


@pytest.mark.parametrize(("heading", "count"), [("CASH BALANCES BY FUND", 0), ("SECURITIES HELD", 16)])
def test_balances_by_fund_are_no_holdings(heading: str, count: int) -> None:
    named = [
        [f"{chr(65 + i)}{chr(66 + i)}{chr(67 + i)} Synthetic", f"{1000 + i:,}.00", f"{2000 + i:,}.00"]
        for i in range(16)
    ]
    page = _page([[heading], ["Name", "Cost", "Market Value"], *named, ["Total", "16,120.00", "32,120.00"]])
    assert sum(map(len, columns.listed([page]).values())) == count
