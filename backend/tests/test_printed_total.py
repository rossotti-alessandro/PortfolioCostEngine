"""The holdings read against the total a statement prints (SC-5.92). SYNTHETIC pages."""

from decimal import Decimal as D

import pytest

from pce.analysis import analyse
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.extraction import totals
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact
from pce.extraction.parsers import _add_printed_total

HELD = [D("60000.00"), D("40000.00")]


def _page(*lines: list[str], number: int = 1) -> PageInfo:
    rows = [
        Line(
            number,
            [Cell(t, (40 + 150 * j, 50 + 12 * i, 180 + 150 * j, 58 + 12 * i)) for j, t in enumerate(cells)],
            "pdfplumber-text",
        )
        for i, cells in enumerate(lines)
    ]
    return PageInfo(number, 792, 612, "pdfplumber-text", rows)


@pytest.mark.parametrize(
    "label",
    [
        "Total",
        "Portfolio Totals",
        "Ending Account Value",
        "Market Value on Jun 30, 2024",
        "Total of Your Account",
        "Total Market Value as of 4/29/2022",
        "TOTAL IN GBP",
        "Closing value for 31 March 2025",
        "Gesamtvermögen",
        "Totale portafoglio",
        "Total du portefeuille",
    ],
)
def test_a_total_that_the_holdings_add_up_to_is_found(label: str) -> None:
    found = totals.find([_page(["Alpha", "60,000.00"], [label, "95,000.00", "100,000.00"])], HELD)
    assert found and found.agrees and found.value == D("100000.00")


def test_whole_units_may_be_off_by_half_a_unit_each() -> None:
    pages = [_page(["Portfolio total", "100,001"])]
    assert totals.find(pages, [D(60000), D(40000)]).agrees  # type: ignore[union-attr]
    assert not totals.find([_page(["Portfolio total", "100,005"])], [D(60000), D(40000)]).agrees  # type: ignore[union-attr]


def test_a_larger_stated_total_shows_what_was_not_read() -> None:
    found = totals.find([_page(["Total equities", "100,500.00"], ["Total portfolio", "130,000.00"])], HELD)
    assert found and not found.agrees and found.value == D("130000.00")


def test_cash_that_was_not_read_is_missing_from_the_account_value() -> None:
    lines = [["Portfolio Value", "100,000.00"], ["Cash Balance", "329.40"]]
    assert totals.find([_page(*lines)], HELD).agrees  # type: ignore[union-attr]
    found = totals.find([_page(*lines, ["Your Current Account Value", "100,329.40"])], HELD)
    assert found and not found.agrees and found.value == D("100329.40")


def test_a_plain_total_that_disagrees_counts_only_when_printed_twice() -> None:
    once = _page(["Total", "130,000.00"])
    assert totals.find([once], HELD) is None
    assert totals.find([once, _page(["Total", "130,000.00"], number=2)], HELD).value == D("130000.00")  # type: ignore[union-attr]
    below = _page(["Total", "70,000.00"], ["Total", "70,000.00"])
    assert totals.find([below], HELD) is None


def _position(value: str, currency: str | None = "GBP") -> Fact:
    return Fact(
        key=f"position:{value}",
        kind="position",
        field="market_value",
        label="Alpha",
        value=value,
        currency=currency,
        evidence=Evidence(page=1),
    )


def test_a_total_that_disagrees_needs_one_currency() -> None:
    pages = [_page(["Total portfolio", "130,000.00"])]
    one = _add_printed_total(pages, [_position("60000.00"), _position("40000.00")])
    assert [(f.key, f.value) for f in one if f.kind == "doc_total"] == [("total:assets", "130000.00")]
    two = [_position("60000.00"), _position("40000.00", "USD")]
    assert _add_printed_total(pages, two) == two


@pytest.mark.parametrize(("total", "status"), [("100001", "pass"), ("130000", "fail")])
def test_the_analysis_says_whether_all_was_read(total: str, status: str) -> None:
    doc = {
        "id": 1,
        "filename": "statement-SYNTHETIC.pdf",
        "doc_type": "portfolio_statement",
        "profile": {"institution": "Synthetic Bank", "jurisdiction": "CH", "currency": "CHF"},
    }
    facts = [
        {
            "id": i,
            "document_id": 1,
            "status": "extracted",
            "isin": None,
            "fee_code": None,
            "measurement": None,
        }
        | {"key": f"k{i}", "label": label, "value": value, "currency": "CHF", "extra": extra}
        | {"kind": kind, "field": "market_value"}
        for i, kind, label, value, extra in (
            (1, "position", "Alpha", "60000", {}),
            (2, "position", "Beta", "40000", {}),
            (3, "doc_total", "Total", total, {"slack": "1.5"}),
        )
    ]
    checks = analyse({"domicile": "CH"}, [doc], facts, PROPOSAL_DEFAULTS)["checks"]
    assert [c["status"] for c in checks if c["key"] == "reconcile:1"] == [status]


def test_a_total_of_one_part_gives_way_to_the_total_of_the_account() -> None:
    part = Fact(
        key="total:assets",
        kind="doc_total",
        field="total_assets",
        label="Total",
        value="30000.00",
        currency="GBP",
        evidence=Evidence(page=1),
    )
    pages = [_page(["Total", "30,000.00"], ["Value of your account", "130,000.00"])]
    got = _add_printed_total(pages, [_position("60000.00"), _position("40000.00"), part])
    assert [f.value for f in got if f.kind == "doc_total"] == ["130000.00"]
