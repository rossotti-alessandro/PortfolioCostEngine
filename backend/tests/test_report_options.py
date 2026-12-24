"""SC-8.45: report options touch only their section, never hide a gap or move a total. SYNTHETIC."""

from __future__ import annotations

import base64
import io
import json
import os
import tempfile
from decimal import Decimal

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pdfplumber
import pytest
from conftest import session_headers
from fastapi.testclient import TestClient
from pydantic import ValidationError
from test_report_totals import BANK, _text, result  # noqa: F401  (result is a fixture)

from pce.analysis import analyse
from pce.api import app, client_safe
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.report import IT, italian, render_client_report
from pce.report_options import ReportOptions, ReviewReport, Sections, bank_rows, product_rows

client = TestClient(app)
SENIOR = session_headers("rep-firm", "rep.senior", "senior")
VIEWER = session_headers("rep-firm", "rep.viewer", "viewer")
OTHER = session_headers("rep-other", "rep.other", "senior")
OFF = dict.fromkeys(Sections.model_fields, False)
HEADINGS = {
    "banks": "Cost at each bank",
    "products": "What each fund and product costs",
    "hidden_costs": "Hidden costs, item by item",
    "other_funds": "If some funds were replaced",
    "documents_needed": "Documents that would complete the review",
    "glossary": "Words used in this report",
    "sources": "Appendix – every number and its source",
}


def _png(side: int = 20) -> str:
    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (side, side), "#7A1F2B").save(out, "PNG")
    return "data:image/png;base64," + base64.b64encode(out.getvalue()).decode()


@pytest.fixture
def two_banks(result: dict) -> dict:  # noqa: F811
    """Bank A holds a fund with a known cost and one without; bank B documents no cost at all."""
    docs = [
        {"id": n, "filename": f"{n}-SYNTHETIC.pdf", "doc_type": "portfolio_statement",
         "profile": {"institution": bank, "jurisdiction": "CH", "currency": "CHF", "as_of": "2026-09-30"}}
        for n, bank in ((1, "Synthetic A"), (2, "Synthetic B"))
    ]  # fmt: skip
    kid = {"id": 3, "filename": "kid-SYNTHETIC.pdf", "doc_type": "kid",
           "profile": {"isin": "ZZGEQLDRA013", "as_of": "2026-01-01"}}  # fmt: skip

    def fact(i: int, doc: int, kind: str, label: str, value: str, isin: str | None, code: str | None) -> dict:
        field = {"position": "market_value", "fee_observed": "amount"}.get(kind, "rate_pct")
        return {"id": i, "document_id": doc, "key": f"{kind}:{i}", "kind": kind, "field": field,
                "label": label, "value": value, "currency": "CHF", "isin": isin, "fee_code": code,
                "measurement": "observed", "status": "extracted", "extra": {}}  # fmt: skip

    facts = [
        fact(1, 1, "position", "Synthetic Fund One", "900000", "ZZGEQLDRA013", None),
        fact(2, 2, "position", "Synthetic Fund Two", "100000", "ZZEMMKTA0019", None),
        fact(3, 1, "fee_observed", "Custody fees", "1800", None, "CUSTODY_FEE"),
    ]
    r = client_safe(analyse({"domicile": "CH"}, [*docs, kid], facts, PROPOSAL_DEFAULTS))
    return {**result, **r, "documents": docs, "review_points": []}


@pytest.mark.parametrize("name", HEADINGS)
def test_each_option_controls_only_its_section(two_banks: dict, name: str) -> None:
    two_banks["report"] = {"sections": {**OFF, "comparison": name == "other_funds", name: True}, "note": ""}
    text = _text(two_banks)
    for other, heading in HEADINGS.items():
        present = other == name and (name != "other_funds" or two_banks["scenarios"]["optimized"]["swaps"])
        assert (heading in text) is bool(present), other


def test_all_options_off_still_print_gaps_state_and_basis(result: dict) -> None:  # noqa: F811
    result["report"] = {"sections": OFF, "note": ""}
    text = _text(result)
    for always in (
        "DRAFT – not approved for client use",
        "What these figures rest on",
        "What we could not verify yet",
        "unknown – not counted as zero",
        "Unknown costs are shown as unknown, never as zero.",
        "The source of every figure is available on request.",
        "All names and figures are synthetic.",
    ):
        assert always in text
    assert "Safe Capital (proposal), same holdings" not in text and "saving" not in text.lower()


def test_without_the_proposal_the_layers_add_up_to_the_headline(result: dict) -> None:  # noqa: F811
    result["report"] = {"sections": OFF, "note": ""}
    cur = result["current"]
    assert sum(map(Decimal, cur["by_layer"].values())) == Decimal(cur["total_known"])
    assert f"Total known CHF {Decimal(cur['total_known']):,.0f}".replace(",", "'") in _text(result)


def test_undetermined_cost_is_a_word_never_chf_0(two_banks: dict) -> None:
    banks = {b["name"]: b for b in bank_rows(two_banks)}
    assert banks["Synthetic A"]["certainty"] == "at_least" and banks["Synthetic A"]["cost"] == "1800.00"
    assert banks["Synthetic B"]["certainty"] == "unknown"
    assert {p["certainty"] for p in product_rows(two_banks)} == {"unknown"}
    text = _text(two_banks)
    assert (
        "Synthetic B CHF 100'000 unknown –" in text and "Funds & ETFs (embedded) * unknown unknown –" in text
    )


def test_known_product_costs_come_from_the_engine() -> None:
    atom = {"instrument_id": "X", "incidence": "embedded", "role": "counted", "recurring": True}
    r = {
        "current": {"atoms": [{**atom, "amount": "10.00"}, {**atom, "amount": "2.50"},
                              {**atom, "amount": "7.50", "role": "included_in_parent"}]},
        "holdings": [{"isin": "X", "name": "Synthetic Fund", "value": "1000"},
                     {"isin": "X", "name": "Synthetic Fund", "value": "250"}],
    }  # fmt: skip
    (row,) = product_rows(r)
    assert (row["cost"], row["value"], row["certainty"]) == ("12.50", Decimal(1250), "known")
    assert row["bps"] == Decimal("100.0")


def test_branding_and_note_print_in_both_languages(result: dict) -> None:  # noqa: F811
    brand = ReportOptions(
        firm_name="Synthetic Firm", contact="Via Esempio 1", legal_note="Extra", logo=_png()
    )
    result["report"] = {"sections": {}, "note": "Buongiorno <b>ciao</b>"}
    for lang, title in (("en", "A note from Synthetic Firm"), ("it", "Una nota di Synthetic Firm")):
        pdf = pdfplumber.open(io.BytesIO(render_client_report(result, lang, brand)))
        text = " ".join(p.filter(lambda o: o.get("size", 0) < 30).extract_text() for p in pdf.pages)
        assert title in text and "Buongiorno <b>ciao</b>" in text  # text, never markup
        assert "Via Esempio 1" in text and "Extra" in text and pdf.pages[0].images
        assert "Safe Capital" not in text


def test_italian_report_names_bank_fees_in_italian_once(result: dict) -> None:  # noqa: F811
    text = _text(result, "it")
    assert "Synthetic Bank · Commissione di consulenza" in text
    assert "Portfolio management fee" not in text and "Custody fees" not in text
    twice = result["current"]["atoms"]
    twice.append({**next(a for a in twice if a["fee_code"] == "CUSTODY_FEE"), "label": f"{BANK} · Depot two"})
    assert "Depot two" in _text(result, "it") and "Custody fees" in _text(result, "it")


def test_every_new_heading_has_italian() -> None:
    assert all(h in IT for h in HEADINGS.values())
    assert italian("Cash drag on JPY cash") == "Rendimento mancato sulla liquidità in JPY"


@pytest.mark.parametrize(
    "bad",
    [
        {"color": "#FFFF00"},
        {"color": "red"},
        {"logo": "data:image/svg+xml;base64,PHN2Zy8+"},
        {"logo": "data:image/png;base64,AAAA"},
        {"logo": _png(2001)},
        {"contact": "日本"},
        {"margin": True},
    ],
)
def test_bad_branding_is_refused(bad: dict) -> None:
    with pytest.raises(ValidationError):
        ReportOptions.model_validate(bad)


def _review(code: str) -> int:
    r = client.post(
        "/api/prospects", json={"code": code, "label": "SYNTHETIC", "domicile": "CH"}, headers=SENIOR
    )
    return r.json()["id"]


def _state(pid: int) -> tuple[dict, dict]:
    a = client.get(f"/api/prospects/{pid}/analysis", headers=SENIOR).json()
    return a["report"], a["approval"]


def test_options_belong_to_the_approval_and_the_tenant() -> None:
    pid = _review("REP-1")
    url = f"/api/prospects/{pid}/report-options"
    settings = client.get("/api/settings", headers=SENIOR).json()
    try:
        assert client.post(f"/api/prospects/{pid}/approve", json={}, headers=SENIOR).status_code == 200
        assert _state(pid)[1]["valid"]
        # the firm's new default does not reach a report that was approved with the old one
        settings["report"]["sections"]["glossary"] = False
        assert client.put("/api/settings", json=settings, headers=SENIOR).status_code == 200
        report, approval = _state(pid)
        assert report["sections"]["glossary"] and approval["valid"]
        # the analyst's words are part of what was approved
        body = ReviewReport(note="SYNTHETIC note").model_dump()
        assert client.put(url, json=body, headers=VIEWER).status_code == 403
        assert client.put(url, json=body, headers=OTHER).status_code == 404
        assert client.put(url, json=body, headers=SENIOR).json()["sections"]["glossary"] is False
        report, approval = _state(pid)
        assert report["note"] == "SYNTHETIC note" and not report["own_sections"] and not approval["valid"]
        pdf = client.get(f"/api/prospects/{pid}/report.pdf?preview=true", headers=SENIOR)
        assert pdf.content.startswith(b"%PDF")
        log = client.get(f"/api/prospects/{pid}/audit", headers=SENIOR).json()
        assert {"report.options", "report.previewed"} <= {e["action"] for e in log}
        assert "SYNTHETIC note" not in json.dumps(log)
    finally:
        settings["report"]["sections"]["glossary"] = True
        client.put("/api/settings", json=settings, headers=SENIOR)


def test_logo_image_stays_out_of_the_activity_log() -> None:
    settings = client.get("/api/settings", headers=SENIOR).json()
    logo = _png()
    body = {**settings, "report": {**settings["report"], "logo": logo}}
    assert client.put("/api/settings", json=body, headers=SENIOR).json()["report"]["logo"] == logo
    admin = session_headers("rep-firm", "rep.admin", "admin")
    log = client.get("/api/audit?action=settings.changed", headers=admin).json()["events"]
    assert log[0]["detail"]["logo_changed"] and "logo" not in log[0]["detail"]["after"]["report"]
    client.put("/api/settings", json=settings, headers=SENIOR)
