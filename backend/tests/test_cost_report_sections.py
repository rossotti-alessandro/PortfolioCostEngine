"""SC-5.29: an ex-post cost report's service costs are never read as the bank's product-cost figure.

SYNTHETIC lines in the layout of a public private-bank costs-and-charges guide: prose above the table
mentions "product cost" and "a third party", which used to switch every following row to product costs.
"""

from __future__ import annotations

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import parse_cost_report


def _page(rows: list[list[str]]) -> list[PageInfo]:
    lines = []
    for i, cells in enumerate(rows):
        y = 80.0 + i * 16
        built, x = [], 40.0
        for text in cells:
            width = max(70.0, 6.5 * len(text))
            built.append(Cell(text, (x, y, x + width, y + 10)))
            x += width + 16
        lines.append(Line(1, built, "pdfplumber-text"))
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_service_costs_are_not_the_reported_product_costs() -> None:
    pages = _page(
        [
            ["In the case of discretionary portfolios, the product cost includes fees due to the bank"],
            ["If the bank receives any distribution payments from a third party in respect of it, these"],
            ["disclosed as \u201cThird party product payments\u201d"],
            ["Service costs (Investment and/or ancillary services)", "21,000.00"],
            ["Ongoing", "20,000.00"],
            ["Product costs", "20,344.08"],
            ["Ongoing", "8,251.37"],
            ["Third party product payments"],
            ["Received by the bank", "600.00"],
        ]
    )
    prof = DocumentProfile(
        doc_type=DocType.COST_REPORT, type_score=3, currency="EUR", institution="Synthetic Bank"
    )
    facts = parse_cost_report(pages, prof)
    product = [f.value for f in facts if f.field == "reported_product_costs"]
    assert product[0] == "20344.08"  # analysis reads the first one as the bank's product-cost figure
    assert "21000.00" not in product and "20000.00" not in product
    assert [f.value for f in facts if f.key == "reported:retrocessions"] == ["600.00"]


def test_a_zero_amount_does_not_hide_the_zero_rate_beside_it(monkeypatch) -> None:
    """A reported "0" amount and the finder's "0.00%" on the same row are two figures: the rate stays
    visible as a mention (held-out gold, cost illustration, 16 Dec)."""
    from pce.extraction import parsers, verify
    from pce.extraction.models import Evidence, Fact

    monkeypatch.setattr(verify, "second_reading", lambda data, facts: None)

    def fact(kind: str, field: str, value: str) -> Fact:
        ev = Evidence(page=1, bbox=[400, 100, 430, 110], snippet="Embedded costs 0 0,00%")
        return Fact(
            key=f"{kind}:{field}", kind=kind, field=field, label="Embedded costs", value=value, evidence=ev
        )

    parsed = [fact("reported", "reported_product_costs", "0")]
    found = [fact("fee_mention", "rate_pct", "0.00"), fact("fee_mention", "amount", "0")]
    extra = parsers._cross_check(parsed, found, b"")
    assert [(f.field, f.value) for f in extra] == [("rate_pct", "0.00")]
