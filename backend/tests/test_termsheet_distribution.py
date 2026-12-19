"""Term-sheet distribution fees: once at purchase unless printed per year (SC-5.35).

Found on public Swiss term sheets in the SC-9.14 wide run: "Bis zu 1.4859% des Emissionspreises" and
"Max. 0.97% des Nominals" were stored as yearly product costs (the second counted in full every year).
Rows as printed on the public term sheets; ISIN SYNTHETIC.
"""

from __future__ import annotations

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import parse_termsheet
from pce.finance.isin import make_synthetic_isin


def _sheet(*rows: list[str]) -> list[PageInfo]:
    isin = make_synthetic_isin("SC535")
    rows = (["ISIN", isin], *rows)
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


def _distribution(*rows: list[str]):
    facts = parse_termsheet(_sheet(*rows), DocumentProfile(doc_type=DocType.TERMSHEET, type_score=5))
    return next(f for f in facts if f.key == "sp:distribution")


def test_distribution_fee_on_the_issue_price_is_a_one_off_entry_cost() -> None:
    f = _distribution(["Vertriebsgebühr", "Bis zu 1.4859% des Emissionspreises (inkl. allfällige MwST);"])
    assert (f.fee_code, f.value, f.measurement) == ("SP_ENTRY_COST", "1.4859", "maximum")
    f = _distribution(["Vertriebskosten", "Max. 0.97% des Nominals"])
    assert (f.fee_code, f.value, f.measurement) == ("SP_ENTRY_COST", "0.97", "maximum")


def test_distribution_fee_per_year_stays_a_running_cost() -> None:
    f = _distribution(["Distribution Fees", "Up to 0.50% p.a. (incl. VAT, if any)"])
    assert (f.fee_code, f.measurement) == ("SP_ONGOING", "maximum")


def test_one_off_distribution_fee_is_inside_a_printed_entry_cost() -> None:
    f = _distribution(["Distribution fee", "1.00% of the issue price"], ["Issuer margin", "2.50%"])
    assert f.fee_code == "SP_ENTRY_COST"
    assert f.extra["included_in"] == "SP_ENTRY_COST"
