"""A price-list parser fact shows the section and column the finder found for its value. SYNTHETIC."""

from __future__ import annotations

from test_extraction_strategy import _page

from pce.extraction import parsers, verify
from pce.extraction.finder import find_fees
from pce.extraction.models import DocType, DocumentProfile


def test_parser_fact_shows_the_section_the_finder_found(monkeypatch) -> None:
    """SYNTHETIC price list: two products print the same "Minimum courtage" row. The parser reads the
    row alone; the finder names the product section. The section joins the parser fact's evidence, so
    both figures stay tellable apart."""
    monkeypatch.setattr(verify, "second_reading", lambda data, facts: None)
    page = _page(
        [
            [("Brokerage fees SYNTHETIC", 50)],
            [("Bonds in CHF", 50)],
            [("Up to 50'000", 50), ("0.80 %", 300)],
            [("Minimum courtage", 50), ("CHF 70", 300)],
            [("Bonds in foreign currency", 50)],
            [("Up to 50'000", 50), ("0.90 %", 300)],
            [("Minimum courtage", 50), ("CHF 90", 300)],
        ]
    )
    prof = DocumentProfile(doc_type=DocType.TARIFF, type_score=3, currency="CHF", institution="Synthetic")
    parsed = parsers.parse_tariff([page], prof)
    assert any(f.value == "90" and "foreign" not in f.label for f in parsed)  # the parser's row-only label
    extra = parsers._cross_check(parsed, find_fees([page]), b"")
    kept = [f for f in parsed if f.value == "90"]
    assert len(kept) == 1 and kept[0].label == "Minimum courtage"  # the parser's label stays
    assert "Bonds in foreign currency" in kept[0].evidence.snippet
    assert all(f.value not in ("90", "90.00") for f in extra)  # one fact per printed value


def _twin(monkeypatch, field: str, cells: list[tuple[str, int]]):
    """SYNTHETIC one-row price list and a hand-made parser fact on that row with the given field."""
    monkeypatch.setattr(verify, "second_reading", lambda data, facts: None)
    page = _page([[("Custody fees SYNTHETIC", 50)], cells])
    found = find_fees([page])
    row = page.lines[1]
    parsed = parsers.Fact(
        key="rule:CUSTODY_FEE:x",
        kind="fee_rule",
        field=field,
        label="Custody fee",
        value="0.75",
        fee_code="CUSTODY_FEE",
        evidence=parsers._ev(row, page),
    )
    return parsed, parsers._cross_check([parsed], found, b"")


def test_a_rate_the_parser_took_for_an_amount_is_not_an_agreement(monkeypatch) -> None:
    """The row prints "0.75 %"; a parser fact "minimum 0.75" misread it. The finder's rate stays."""
    parsed, extra = _twin(monkeypatch, "minimum", [("Custody fee", 50), ("0.75 %", 300)])
    assert [f.value for f in extra if f.field == "rate_pct"] == ["0.75"]
    assert parsed.review.status == "needs_review" and "linkers_disagree" in parsed.review.reasons


def test_an_alternative_price_is_never_shown_as_settled(monkeypatch) -> None:
    parsed, _ = _twin(monkeypatch, "rate_alternative", [("Custody fee", 50), ("0.75 %", 300)])
    assert parsed.review.status == "needs_review" and "price_alternative" in parsed.review.reasons
