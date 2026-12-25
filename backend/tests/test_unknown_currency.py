"""An amount whose currency nobody knows is in no total until a person says it (SC-5.82). SYNTHETIC."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pytest
from conftest import session_headers
from fastapi.testclient import TestClient

from pce import api
from pce.analysis import analyse
from pce.demo.spec import PROPOSAL_DEFAULTS
from pce.extraction.models import DocType, DocumentProfile, Evidence, ExtractionResult, Fact, Review

client = TestClient(api.app)
A = session_headers("ccy-firm", "ccy.analyst", "analyst")
V = session_headers("ccy-firm", "ccy.viewer", "viewer")


def _fact(name: str, value: str, currency: str | None, *reasons: str) -> Fact:
    review = Review(status="needs_review", reasons=list(reasons)) if reasons else None
    return Fact(
        key=f"position:name:{name}", kind="position", field="market_value", label=name, value=value,
        currency=currency, review=review, extra={"review": review.model_dump()} if review else {},
        evidence=Evidence(page=1, bbox=[0, 0, 1, 1], snippet=name, engine="test", confidence=1),
    )  # fmt: skip


FACTS = [
    ("Alpha Fund", "1000.00", None),
    ("Beta Fund", "500.00", "CHF"),
    ("Gamma Fund", "70.00", None, "dollar_unclear"),
    ("Delta Fund", "9.00", None, "currency_unclear"),
]


def test_an_amount_without_a_currency_is_not_counted_as_francs():
    doc = {
        "id": 1,
        "filename": "s-SYNTHETIC.pdf",
        "doc_type": "portfolio_statement",
        "profile": {"institution": "B"},
    }
    facts = [
        {**_fact(*f).model_dump(), "id": i, "document_id": 1, "status": "extracted"}
        for i, f in enumerate(FACTS)
    ]
    r = analyse({"domicile": "CH"}, [doc], facts, PROPOSAL_DEFAULTS)
    assert [h["value"] for h in r["holdings"]] == [None, "500.00", None, None]
    [check] = [c for c in r["checks"] if c["key"] == "currency_unknown:1"]
    assert (check["status"], check["fact_ids"]) == ("fail", [0, 2, 3])


@pytest.fixture
def doc(monkeypatch, statement_pdf) -> int:
    """A stored statement whose reading gives FACTS."""

    def read(*_):
        prof = DocumentProfile(doc_type=DocType.PORTFOLIO_STATEMENT, type_score=1, institution="B")
        return ExtractionResult(profile=prof, facts=[_fact(*f) for f in FACTS], extractor_version="t"), []

    monkeypatch.setattr(api.documents, "extract", read)
    codes = len(client.get("/api/prospects", headers=A).json())
    body = {"code": f"CCY-{codes}", "label": "SYNTHETIC", "domicile": "CH"}
    pid = client.post("/api/prospects", json=body, headers=A).json()["id"]
    files = [("files", ("s.pdf", statement_pdf.read_bytes(), "application/pdf"))]
    client.post(f"/api/prospects/{pid}/documents", files=files, headers=A)
    [d] = client.get(f"/api/prospects/{pid}/documents", headers=A).json()
    assert d["without_currency"] == 3
    return d["id"]


def _currencies(did: int) -> list[str | None]:
    facts = client.get(f"/api/documents/{did}/facts", headers=A).json()
    return [f["currency"] for f in sorted(facts, key=lambda f: f["label"])]


def test_the_chosen_currency_fills_the_gaps_only_and_survives_a_new_reading(doc):
    url = f"/api/documents/{doc}/currency"
    assert client.put(url, json={"currency": "EUR"}, headers=V).status_code == 403
    assert client.put(url, json={"currency": "euro"}, headers=A).status_code == 422
    assert client.put(url, json={"currency": "EUR"}, headers=A).json() == {"amounts": 2}
    want = ["EUR", "CHF", None, "EUR"]  # Alpha, Beta, Delta (its row prints another currency), Gamma
    assert _currencies(doc) == want
    assert client.post(f"/api/documents/{doc}/reread", headers=A).status_code == 200
    assert _currencies(doc) == want


def test_the_currency_of_one_value_can_be_corrected_and_undone(doc):
    fact = next(
        f for f in client.get(f"/api/documents/{doc}/facts", headers=A).json() if f["label"] == "Delta Fund"
    )
    url = f"/api/facts/{fact['id']}/review"
    body = {"action": "correct", "value": "9.00", "currency": "USD", "reason": "SYNTHETIC check"}
    assert client.post(url, json=body, headers=A).json()["currency"] == "USD"
    assert client.post(url, json={"action": "reset"}, headers=A).json()["currency"] is None
