"""KID costs come from the KID, not from a distributor's pages appended after it (SC-5.36).

Found on a public structured-product KID in the SC-9.14 wide run: two pages after "Autres informations
pertinentes" estimate the distributor's costs, and their "Coûts de transaction 2,00%" (brokerage at
purchase) became the product's yearly transaction cost. Rows as printed; ISIN SYNTHETIC.
"""

from __future__ import annotations

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import parse_kid
from pce.finance.isin import make_synthetic_isin


def _page(number: int, rows: list[list[str]]) -> PageInfo:
    lines = [
        Line(
            number,
            [
                Cell(t, (50.0 + 200 * i, 100.0 + 14 * n, 240.0 + 200 * i, 110.0 + 14 * n))
                for i, t in enumerate(r)
            ],
            "pdfplumber-text",
        )
        for n, r in enumerate(rows)
    ]
    return PageInfo(number, 595.0, 842.0, "pdfplumber-text", lines)


def _costs(*extra: PageInfo) -> dict[str, str]:
    kid = _page(
        1,
        [
            [f"SYNTHETIC autocall note ISIN {make_synthetic_isin('SC536')}"],
            [
                "Frais de gestion et autres frais",
                "0,50% de la valeur de votre investissement par an",
                "49 EUR",
            ],
            ["Autres informations pertinentes"],
            ["La documentation est disponible sur le site de l'initiateur."],
        ],
    )
    facts = parse_kid([kid, *extra], DocumentProfile(doc_type=DocType.KID, type_score=5))
    return {f.fee_code: f.value for f in facts if f.kind == "product_cost" and f.field == "rate_pct"}


def test_distributor_pages_after_the_kid_add_no_product_cost() -> None:
    appended = _page(
        2,
        [
            ["Estimation des coûts et frais liés à ce produit structuré"],
            ["Coûts de transaction", "EUR 20,00", "2,00%", "EUR 21,20", "2,12%"],
            ["Frais de courtage", "EUR 20,00", "2,00%", "EUR 20,00", "2,00%"],
        ],
    )
    assert _costs(appended) == {"FUND_ONGOING": "0.50"}


def test_kid_without_appended_pages_is_unchanged() -> None:
    assert _costs() == {"FUND_ONGOING": "0.50"}


def test_same_words_as_a_label_before_the_cost_table_end_nothing() -> None:
    """Some KIDs print "Sonstige zweckdienliche Angaben:" as a label on page 1, before the costs."""
    first = _page(
        1,
        [
            [f"SYNTHETIC fund ISIN {make_synthetic_isin('SC536')}"],
            ["Sonstige zweckdienliche Angaben:"],
            ["Verwaltungsgebühren und sonstige Verwaltungs- oder Betriebskosten", "1,95 %", "195 EUR"],
        ],
    )
    facts = parse_kid([first], DocumentProfile(doc_type=DocType.KID, type_score=5))
    assert {f.fee_code: f.value for f in facts if f.field == "rate_pct"} == {"FUND_ONGOING": "1.95"}
