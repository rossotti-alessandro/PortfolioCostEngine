"""An insurance policy's KID keeps its costs off the fund it invests in (SC-5.34).

Found on a public unit-linked insurance KID in the SC-9.14 wide run: the policy's costs (entry 0.20%,
ongoing 1.00%) were stored on the ISIN of the ETF option the KID describes, so a client holding that ETF
directly would have been charged the policy's costs. Layout as in the public KIDs, SYNTHETIC names.
"""

from __future__ import annotations

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import parse_kid


def _kid(title: str) -> list[PageInfo]:
    rows = [
        [title],
        ["Anlageoption: SYNTHETIC World Equity ETF, ISIN IE00B4L5Y983"],
        ["Verwaltungsgebühren und sonstige Verwaltungs- oder Betriebskosten", "1,00 %", "100 EUR"],
        ["Transaktionskosten", "0,05 %", "5 EUR"],
    ]
    lines = [
        Line(
            1,
            [
                Cell(t, (50.0 + 200 * i, 100.0 + 14 * n, 240.0 + 200 * i, 110.0 + 14 * n))
                for i, t in enumerate(r)
            ],
            "pdfplumber-text",
        )
        for n, r in enumerate(rows)
    ]
    return [PageInfo(1, 595.0, 842.0, "pdfplumber-text", lines)]


def test_policy_kid_costs_are_not_linked_to_the_fund_isin() -> None:
    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    facts = parse_kid(
        _kid("Produkt: SYNTHETIC Fondsgebundene Rentenversicherung, Synthetic Lebensversicherung AG"), prof
    )
    costs = [f for f in facts if f.kind == "product_cost"]
    assert costs and all(f.isin is None for f in costs)
    assert any("Insurance policy KID" in w and "IE00B4L5Y983" in w for w in prof.warnings)


def test_fund_kid_keeps_its_isin() -> None:
    prof = DocumentProfile(doc_type=DocType.KID, type_score=5)
    facts = parse_kid(
        _kid("Produkt: SYNTHETIC World Equity ETF, Hersteller: Synthetic Asset Management Ltd"), prof
    )
    costs = [f for f in facts if f.kind == "product_cost"]
    assert costs and all(f.isin == "IE00B4L5Y983" for f in costs)
    assert not any("Insurance policy KID" in w for w in prof.warnings)
