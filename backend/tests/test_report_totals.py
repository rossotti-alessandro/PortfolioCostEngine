"""SC-8.42: every total in the client PDF adds up or says why not, and the Italian PDF holds no English.

Found by the QA judge run of 2026-12-24 on the two-bank pack. SYNTHETIC.
"""

from __future__ import annotations

import io
from decimal import Decimal

import pdfplumber
import pytest

from pce.analysis import analyse
from pce.api import client_safe
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.report import render_client_report
from pce.review_points import review_points

BANK = "Synthetic Bank"


def _fee(i: int, label: str, code: str, value: str) -> dict:
    return {"id": i, "document_id": 2, "key": f"fee:{i}", "kind": "fee_observed", "field": "amount",
            "label": label, "value": value, "currency": "CHF", "isin": None, "fee_code": code,
            "measurement": "observed", "status": "extracted", "extra": {}}  # fmt: skip


@pytest.fixture
def result() -> dict:
    prof = {"institution": BANK, "jurisdiction": "CH", "currency": "CHF", "as_of": "2026-09-30",
            "period_start": "2026-01-01", "period_end": "2026-09-30"}  # fmt: skip
    docs = [{"id": 2, "filename": "s-SYNTHETIC.pdf", "doc_type": "portfolio_statement", "profile": prof}]
    fund = {"id": 1, "document_id": 2, "key": "pos:1", "kind": "position", "field": "market_value",
            "label": "Synthetic World Fund", "value": "1000000", "currency": "CHF", "isin": "LU0815114383",
            "fee_code": None, "measurement": "observed", "status": "extracted", "extra": {}}  # fmt: skip
    facts = [
        fund,
        _fee(2, "Portfolio management fee", "ADVISORY_FEE", "9000"),
        _fee(3, "Custody fees", "CUSTODY_FEE", "2730"),
        _fee(4, "Swiss federal stamp duty", "STAMP_DUTY_CH", "273"),
    ]
    r = client_safe(analyse({"domicile": "CH"}, docs, facts, PROPOSAL_DEFAULTS))
    r["prospect"] = {"code": "P-SYN", "label": "SYNTHETIC prospect", "synthetic": True}
    r["snapshot_hash"] = "0" * 64
    r["documents"] = docs
    r["review_points"] = review_points(r)
    return r


def _pages(r: dict, lang: str = "en") -> list:
    pages = pdfplumber.open(io.BytesIO(render_client_report(r, lang))).pages
    return [p.filter(lambda o: o.get("size", 0) < 30) for p in pages]  # no rotated watermark letters


def _text(r: dict, lang: str = "en") -> str:
    return " ".join(" ".join(p.extract_text() or "" for p in _pages(r, lang)).split())


def test_saving_tile_and_note_state_what_is_left_out(result: dict) -> None:
    out = Decimal(result["current"]["total_known"]) - Decimal(
        result["scenarios"]["current_comparable"]["total_known"]
    )
    assert out == Decimal("365.00")  # 273 x 365/273
    text = _text(result)
    assert "like for like" in text and "(CHF 365)" in text


def test_unknown_costs_are_left_out_not_included(result: dict) -> None:
    text = _text(result)
    assert "* leaves out costs that could not be quantified" in text
    assert "includes costs that could not" not in text


def test_appendix_says_scaled_to_a_year_and_sums_to_the_headline(result: dict) -> None:
    last = " ".join((_pages(result)[-1].extract_text() or "").split())
    items = _pages(result)[-1].crop((0, 0, 255, 841))  # the first column: names wrap inside their cell
    first = " ".join((items.extract_text() or "").split())
    assert first.count("printed for 273 days, scaled to a year") == 3
    assert "not in the comparison" in first
    total = f"{Decimal(result['current']['total_known']):,.2f}".replace(",", "'")
    assert f"Total known {total}" in last


def test_open_points_match_the_report_screen(result: dict) -> None:
    assert any(x["kind"] == "not_determined" for x in result["review_points"]) and result["requests"]
    shown = sum(x["kind"] != "not_determined" for x in result["review_points"])
    assert f"{shown} points still to review" in _text(result)


def test_italian_pdf_has_no_english_and_stays_inside_the_page(result: dict) -> None:
    text = _text(result, "it")
    for english in ("Key Information", "KID for", "Swiss stamp duty is", "excluded from", "product costs"):
        assert english not in text
    for page in _pages(result, "it"):
        assert max(w["x1"] for w in page.extract_words()) <= float(page.width) - 35
