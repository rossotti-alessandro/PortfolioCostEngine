"""SC-8.37: the client PDF never prints a 0-to-0 hidden-cost range, and the Italian PDF names fees in Italian.

Found by the SC-9.13 QA run on the two-bank SYNTHETIC pack (2026-12-16).
"""

from __future__ import annotations

import io

import pdfplumber

from pce.analysis import analyse
from pce.api import client_safe
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.report import chf, render_client_report

PROF = {"institution": "Synthetic Bank", "jurisdiction": "CH", "currency": "CHF", "as_of": "2025-12-31"}


def _report(hidden: dict | None) -> dict:
    docs = [
        {"id": 2, "filename": "statement-SYNTHETIC.pdf", "doc_type": "portfolio_statement", "profile": PROF}
    ]
    facts = [
        {"id": 1, "document_id": 2, "key": "pos:1", "kind": "position", "field": "market_value",
         "label": "Nestle SA Reg", "value": "100000", "currency": "CHF", "isin": "CH0038863350",
         "fee_code": None, "measurement": "observed", "status": "extracted", "extra": {}},
        {"id": 2, "document_id": 2, "key": "fee:custody", "kind": "fee_observed", "field": "amount",
         "label": "Custody fees", "value": "250", "currency": "CHF", "isin": None,
         "fee_code": "CUSTODY_FEE", "measurement": "observed", "status": "extracted", "extra": {}},
    ]  # fmt: skip
    r = client_safe(analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS))
    r["prospect"] = {"code": "P-SYN", "label": "SYNTHETIC prospect", "synthetic": True}
    r["snapshot_hash"] = "0" * 64
    r["hidden_range"] = hidden
    return r


def _text(r: dict, lang: str = "en") -> str:
    pdf = render_client_report(r, lang)
    # without the rotated SYNTHETIC DEMO watermark, whose letters land between words
    pages = [p.filter(lambda o: o.get("size", 0) < 30) for p in pdfplumber.open(io.BytesIO(pdf)).pages]
    return " ".join(" ".join(p.extract_text() or "" for p in pages).split())


def test_zero_range_says_none_estimated_not_chf_0_to_chf_0() -> None:
    r = _report({"low": "0", "high": "0", "estimated": 1, "not_estimated": 4})
    en, it = _text(r), _text(r, "it")
    assert "CHF 0 to CHF 0" not in en and "da CHF 0 a CHF 0" not in it
    assert "4 not estimated" in en and "4 non stimati" in it


def test_real_range_prints_as_before() -> None:
    r = _report({"low": "0", "high": "1704.74", "estimated": 2, "not_estimated": 3})
    assert "CHF 0 to CHF 1'705 a year" in _text(r)


def test_italian_pdf_names_taxonomy_fees_in_italian() -> None:
    r = _report(None)
    assert "Diritti di custodia" in _text(r, "it")
    assert "Custody / safekeeping fee" in _text(r)


def _with_stamp_duty() -> dict:
    """Same prospect plus Swiss stamp duty: in the all-in total, out of the like-for-like comparison."""
    docs = [
        {"id": 2, "filename": "statement-SYNTHETIC.pdf", "doc_type": "portfolio_statement", "profile": PROF}
    ]
    facts = [
        {"id": 1, "document_id": 2, "key": "pos:1", "kind": "position", "field": "market_value",
         "label": "Nestle SA Reg", "value": "100000", "currency": "CHF", "isin": "CH0038863350",
         "fee_code": None, "measurement": "observed", "status": "extracted", "extra": {}},
        {"id": 2, "document_id": 2, "key": "fee:custody", "kind": "fee_observed", "field": "amount",
         "label": "Custody fees", "value": "250", "currency": "CHF", "isin": None,
         "fee_code": "CUSTODY_FEE", "measurement": "observed", "status": "extracted", "extra": {}},
        {"id": 3, "document_id": 2, "key": "fee:stamp", "kind": "fee_observed", "field": "amount",
         "label": "Stamp duty", "value": "75", "currency": "CHF", "isin": None,
         "fee_code": "STAMP_DUTY_CH", "measurement": "observed", "status": "extracted", "extra": {}},
    ]  # fmt: skip
    r = client_safe(analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS))
    r["prospect"] = {"code": "P-SYN", "label": "SYNTHETIC prospect", "synthetic": True}
    r["snapshot_hash"] = "0" * 64
    r["hidden_range"] = None
    return r


def test_headline_is_the_all_in_total_then_like_for_like() -> None:
    """SC-8.38 (Ale, 2026-12-16): the PDF leads with the dashboard total; the saving stays like-for-like."""
    r = _with_stamp_duty()
    assert r["current"]["total_known"] != r["scenarios"]["current_comparable"]["total_known"]
    en, it = _text(r), _text(r, "it")
    allin = chf(r["current"]["total_known"]).replace("\u00a0", " ")
    lfl = chf(r["scenarios"]["current_comparable"]["total_known"]).replace("\u00a0", " ")
    assert "Current annual cost, all-in" in en and allin in en
    assert en.index(allin) < en.index("Like-for-like")
    assert f"Like-for-like: {lfl} today" in en and "Swiss securities transfer stamp duty" in en
    assert "Costo annuo oggi, tutto" in it and "Tassa di bollo federale" in it


def test_no_like_for_like_line_without_excluded_costs() -> None:
    en = _text(_report(None))
    assert "Current annual cost, all-in" in en and "Like-for-like:" not in en


def test_half_a_franc_rounds_as_on_the_screen() -> None:
    """SC-8.60: the PDF said CHF 31'100 where the screen said CHF 31'101."""
    assert chf("31100.50") == "CHF\u00a031'101" and chf("2.345", 2) == "CHF\u00a02.35"
    assert chf("-0.5") == "CHF\u00a0\u22121"
