"""The holdings gold is consistent with itself, and its scorer counts what an analyst would call wrong."""

import json
from decimal import Decimal

import pytest

from pce.evaluation import holdings
from pce.evaluation.factory import corpus

PAGES = holdings.load(holdings.PARTS + holdings.FRESH)
FRESH = corpus.ROOT / "data" / "gold" / "fresh"
# value = quantity x price x this: a bond is priced per 100, an option per contract
FACTORS = [Decimal(f) for f in ("1", "0.01", "50", "1000")]


def test_every_page_belongs_to_a_labelled_document() -> None:
    known = {p["id"] for path in FRESH.glob("*/pages.json") for p in json.loads(path.read_text("utf-8"))}
    assert {p.page_id for p in PAGES} <= known
    assert len({p.page_id for p in PAGES}) == len(PAGES)


@pytest.mark.parametrize("page", [p for p in PAGES if p.total], ids=lambda p: p.page_id)
def test_values_add_up_to_the_printed_total(page: holdings.Page) -> None:
    assert sum(Decimal(r.value) for r in page.rows if r.value) == Decimal(page.total)


@pytest.mark.parametrize("page", [p for p in PAGES if p.rows and not p.total], ids=lambda p: p.page_id)
def test_quantity_times_price_gives_the_value(page: holdings.Page) -> None:
    """Catches a misread digit on the pages that print no total. A printed price is rounded, and so is a
    quantity with decimals."""
    for r in page.rows:
        if not (r.quantity and r.price and r.value) or r.price_currency:
            continue  # the exchange rate is not on the page
        q, p, v = Decimal(r.quantity), Decimal(r.price), Decimal(r.value)
        slack = abs(q) * Decimal(1).scaleb(p.as_tuple().exponent)
        if "." in r.quantity:
            slack += p * Decimal(1).scaleb(q.as_tuple().exponent)
        assert any(abs(q * p * f - v) <= slack * f + 1 for f in FACTORS), r


def _fact(label: str, value: str, **extra: str) -> dict:
    return {"label": label, "value": value, "currency": "CHF", "isin": None, "evidence": {}, "extra": extra}


def test_score_counts_found_wrong_and_fields() -> None:
    page = holdings.Page("x-1", "2025-12-31", "CHF", None, [holdings.Holding("Nestle N", "10", "90", "900")])
    page.rows.append(holdings.Holding("Private fund", "5"))  # printed without a value
    facts = [
        _fact("NESTLE N", "900.00", quantity="10", price="91"),
        _fact("Private fund", "500"),  # a value the page does not print
        _fact("Total shares", "900"),  # a subtotal
        _fact("Cash", "0.00"),  # an empty account is not an error
    ]
    n = holdings.score(page, facts, {"as_of": "2025-12-30"})
    assert (n["holdings"], n["found"], n["wrong"]) == (1, 1, 2)
    assert n["misread"] == 1  # 91 for a printed 90; "wrong" looks at values only
    assert (n["quantity"], n["price"], n["currency"], n["date"], n["date_wrong"]) == (1, 0, 1, 0, 1)
    page.rows[0].currency = "HKD"  # this value is not in the page's currency
    n = holdings.score(page, facts, {})
    assert (n["currency"], n["currency_wrong"]) == (0, 1)


def test_a_whole_document_is_scored_on_its_labelled_page_only() -> None:
    facts = [_fact("Nestle N", "900") | {"evidence": {"page": n}} for n in (3, 4)]
    assert holdings.on_page(facts, 4) == facts[1:]
