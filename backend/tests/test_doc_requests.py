"""Missing-document requests after they are asked for (SC-8.33). SYNTHETIC banks and ISINs."""

from __future__ import annotations

from datetime import date

from pce.doc_requests import letter_pdf, received

DOCS = [
    {
        "id": 1,
        "filename": "beta_costs.pdf",
        "doc_type": "cost_report",
        "institution": "Bank Beta (Synthetic) SA",
    },
    {
        "id": 2,
        "filename": "alpha_costs.pdf",
        "doc_type": "cost_report",
        "institution": "Bank Alpha (Synthetic)",
    },
    {"id": 3, "filename": "kid_em.pdf", "doc_type": "kid", "institution": "Some Fund Manager SA"},
    {"id": 4, "filename": "kid_other.pdf", "doc_type": "kid", "institution": "Some Fund Manager SA"},
    {
        "id": 5,
        "filename": "beta_statement.pdf",
        "doc_type": "portfolio_statement",
        "institution": "Bank Beta",
    },
]
ISINS = {3: {"ZZEMMKTA0019"}, 4: {"ZZOTHER00011"}, 5: {"ZZEMMKTA0019"}}


def req(key: str, doc_type: str, inst: str = "Bank Beta (Synthetic)") -> dict:
    return {"key": key, "document_type": doc_type, "institution": inst}


def test_kid_marks_only_the_request_for_its_own_isin():
    hit = received(req("kid:ZZEMMKTA0019", "kid_priips"), DOCS, ISINS)
    assert [d["document_id"] for d in hit] == [
        3
    ]  # not the other KID, not the statement holding the same ISIN
    assert received(req("kid:ZZNOTHERE017", "kid_priips"), DOCS, ISINS) == []


def test_document_from_another_bank_never_marks_a_request():
    hit = received(req("cost_report:Bank Beta (Synthetic)", "annual_cost_report"), DOCS, ISINS)
    assert [d["document_id"] for d in hit] == [1]  # legal suffix "SA" ignored, Alpha's report not counted
    assert received(req("tariff:Bank Beta (Synthetic)", "custody_tariff"), DOCS, ISINS) == []


def test_unknown_request_type_marks_nothing():
    assert received(req("fx:Bank Beta (Synthetic):USD", "fx_rate"), DOCS, ISINS) == []


def test_letter_is_a_pdf_in_both_languages():
    for lang in ("en", "it"):
        pdf = letter_pdf(
            "Bank Beta (Synthetic)", "SYNTHETIC Client", ["Annual cost report"], lang, date(2026, 12, 2)
        )
        assert pdf.startswith(b"%PDF") and len(pdf) > 1000
