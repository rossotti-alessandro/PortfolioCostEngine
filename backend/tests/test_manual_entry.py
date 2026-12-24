"""Figures typed by hand and documents read again (SC-8.34). SYNTHETIC data only."""

import hashlib
import os
import tempfile
from pathlib import Path

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers
from fastapi.testclient import TestClient

from pce.analysis import analyse
from pce.api import app
from pce.db import data_dir
from pce.demo.spec import PROPOSAL_DEFAULTS

client = TestClient(app)
A = session_headers("hand-firm", "hand.analyst", "analyst")
V = session_headers("hand-firm", "hand.viewer", "viewer")
S = session_headers("hand-firm", "hand.senior", "senior")
PACK = Path(__file__).resolve().parents[2] / "data/synthetic/prospect_p1042"
BANK = "Bank Hand (Synthetic)"
POSITION = {
    "kind": "position",
    "institution": BANK,
    "label": "Whole portfolio, as told by the prospect",
    "amount": "1000000.00",
    "currency": "CHF",
    "source": "SYNTHETIC: prospect's own summary, meeting of 9 Dec",
}
FEE = {
    "kind": "fee",
    "institution": BANK,
    "label": "Custody fee",
    "amount": "2500.00",
    "currency": "CHF",
    "fee_code": "CUSTODY_FEE",
    "source": "SYNTHETIC: fee letter seen at the meeting, not handed over",
}


def new_prospect(code: str) -> int:
    r = client.post("/api/prospects", json={"code": code, "label": "SYNTHETIC", "domicile": "CH"}, headers=A)
    return r.json()["id"]


def analysis(pid: int) -> dict:
    return client.get(f"/api/prospects/{pid}/analysis", headers=A).json()


def test_one_hand_typed_position_gives_a_full_analysis():
    pid = new_prospect("HAND-1")
    assert analysis(pid)["scorecard"]["verdict"]["reasons"][0]["code"] == "no_positions"
    r = client.post(f"/api/prospects/{pid}/manual", json=POSITION, headers=A)
    assert r.status_code == 201, r.text
    a = analysis(pid)
    assert a["aum"]["total"] == "1000000.00"
    assert "no_positions" not in {x["code"] for x in a["scorecard"]["verdict"]["reasons"]}
    assert a["holdings"][0]["status"] == "manual"
    assert not [c for c in a["checks"] if c["key"].startswith("reconcile:")]  # no printed total to miss
    doc = client.get(f"/api/prospects/{pid}/documents", headers=A).json()[0]
    assert doc["filename"] == f"Entered by hand · {BANK} · positions"
    assert client.get(f"/api/documents/{doc['id']}/file", headers=A).status_code == 404


def test_hand_typed_cost_is_estimated_with_its_source_and_author():
    pid = new_prospect("HAND-2")
    client.post(f"/api/prospects/{pid}/manual", json=POSITION, headers=A)
    assert client.post(f"/api/prospects/{pid}/manual", json=FEE, headers=A).status_code == 201
    atom = next(
        x for x in analysis(pid)["current"]["atoms"] if x["fee_code"] == "CUSTODY_FEE" and x["amount"]
    )
    assert atom["measurement"] == "estimated" and atom["amount"] == "2500.00"
    assert atom["formula"].startswith("entered by hand")
    ev = atom["evidence"][0]
    assert ev["status"] == "manual" and ev["snippet"] == FEE["source"]
    events = client.get(f"/api/prospects/{pid}/audit", headers=A).json()
    assert any(e["action"] == "fact.added_by_hand" and e["user"] == "hand.analyst" for e in events)


def test_undo_returns_a_hand_entry_to_its_typed_value():
    pid = new_prospect("HAND-3")
    fid = client.post(f"/api/prospects/{pid}/manual", json=POSITION, headers=A).json()["fact_id"]
    body = {"action": "correct", "value": "900000", "reason": "SYNTHETIC: typo"}
    client.post(f"/api/facts/{fid}/review", json=body, headers=A)
    client.post(f"/api/facts/{fid}/review", json={"action": "reset"}, headers=A)
    assert analysis(pid)["holdings"][0]["value"] == "1000000.00"
    assert analysis(pid)["holdings"][0]["status"] == "manual"


def test_hand_entry_needs_a_source_a_positive_amount_a_known_cost_type_and_write_rights():
    pid = new_prospect("HAND-4")
    for bad in (
        {**POSITION, "source": ""},
        {**POSITION, "amount": "0"},
        {**POSITION, "amount": "-5"},
        {**FEE, "fee_code": "NOT_A_CODE"},
        {**FEE, "fee_code": None},
    ):
        assert client.post(f"/api/prospects/{pid}/manual", json=bad, headers=A).status_code == 422, bad
    assert client.post(f"/api/prospects/{pid}/manual", json=POSITION, headers=V).status_code == 403


def test_a_document_wins_over_a_hand_entry_for_the_same_bank_and_cost():
    def doc(did: int, prof: dict, value: str, status: str) -> tuple[dict, dict]:
        d = {
            "id": did,
            "filename": f"d{did}-SYNTHETIC",
            "doc_type": "cost_report",
            "profile": {"institution": BANK, "currency": "CHF", **prof},
        }
        f = {
            "id": did * 10,
            "document_id": did,
            "key": f"k{did}",
            "kind": "fee_observed",
            "field": "annual_amount",
            "label": "Custody fee",
            "value": value,
            "currency": "CHF",
            "isin": None,
            "fee_code": "CUSTODY_FEE",
            "measurement": None,
            "status": status,
            "extra": {},
        }
        return d, f  # fmt: skip

    report = doc(1, {"period_start": "2025-01-01", "period_end": "2025-12-31"}, "2000.00", "extracted")
    hand = doc(2, {"manual": True}, "2500.00", "manual")
    for order in ((report, hand), (hand, report)):
        r = analyse({"domicile": "CH"}, [d for d, _f in order], [f for _d, f in order], PROPOSAL_DEFAULTS)
        counted = [
            x for x in r["current"]["atoms"] if x["fee_code"] == "CUSTODY_FEE" and x["role"] == "counted"
        ]
        assert [(x["amount"], x["measurement"]) for x in counted] == [("2000.00", "observed")]
    only_hand = analyse({"domicile": "CH"}, [hand[0]], [hand[1]], PROPOSAL_DEFAULTS)
    [atom] = [x for x in only_hand["current"]["atoms"] if x["fee_code"] == "CUSTODY_FEE"]
    assert (atom["amount"], atom["measurement"], atom["formula"]) == (
        "2500.00",
        "estimated",
        "entered by hand",
    )


def test_read_again_keeps_reviewed_values_and_is_logged(statement_pdf):
    pid = new_prospect("HAND-6")
    client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
        headers=A,
    )
    did = client.get(f"/api/prospects/{pid}/documents", headers=A).json()[0]["id"]
    facts = client.get(f"/api/documents/{did}/facts", headers=A).json()
    assert facts, "the synthetic statement has a fee line"
    kept = facts[0]
    client.post(
        f"/api/facts/{kept['id']}/review",
        json={"action": "correct", "value": "1300", "reason": "SYNTHETIC check"},
        headers=A,
    )
    r = client.post(f"/api/documents/{did}/reread", headers=A)
    assert r.status_code == 200 and r.json()["kept"] == 1, r.text
    after = client.get(f"/api/documents/{did}/facts", headers=A).json()
    assert [f["value"] for f in after if f["id"] == kept["id"]] == ["1300"]
    assert sum(1 for f in after if f["key"] == kept["key"]) == 1  # the new reading of that spot is dropped
    events = client.get(f"/api/prospects/{pid}/audit", headers=A).json()
    assert any(e["action"] == "document.reread" for e in events)
    assert client.post(f"/api/documents/{did}/reread", headers=V).status_code == 403


def test_changing_the_type_reads_every_fee_and_counts_a_reviewed_one_once():
    pid = new_prospect("HAND-8")
    tariff = PACK / "alpha_price_schedule_2026.pdf"
    client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", (tariff.name, tariff.read_bytes(), "application/pdf"))],
        headers=A,
    )
    did = client.get(f"/api/prospects/{pid}/documents", headers=A).json()[0]["id"]
    facts = client.get(f"/api/documents/{did}/facts", headers=A).json()
    ids = [facts[0]["id"], facts[1]["id"]]
    client.post(f"/api/facts/{ids[0]}/review", json={"action": "accept"}, headers=A)
    client.post(
        f"/api/facts/{ids[1]}/review", json={"action": "reject", "reason": "SYNTHETIC check"}, headers=A
    )
    r = client.patch(f"/api/documents/{did}", json={"doc_type": "tariff"}, headers=A)
    assert r.status_code == 200, r.text
    after = client.get(f"/api/documents/{did}/facts", headers=A).json()
    assert sorted(f["key"] for f in after) == sorted(f["key"] for f in facts)
    assert {f["id"]: f["status"] for f in after if f["id"] in ids} == {ids[0]: "accepted", ids[1]: "rejected"}


def test_a_chosen_type_survives_reading_again(statement_pdf):
    pid = new_prospect("HAND-10")
    client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
        headers=A,
    )
    did = client.get(f"/api/prospects/{pid}/documents", headers=A).json()[0]["id"]
    client.patch(f"/api/documents/{did}", json={"doc_type": "cost_report"}, headers=A)
    client.post(f"/api/documents/{did}/reread", headers=A)
    doc = client.get(f"/api/prospects/{pid}/documents", headers=A).json()[0]
    assert doc["profile"]["doc_type"] == doc["doc_type"] == "cost_report"


def test_a_file_that_cannot_be_read_leaves_nothing_on_disk():
    pid = new_prospect("HAND-9")
    broken = b"%PDF-1.4\nSYNTHETIC broken file"
    r = client.post(
        f"/api/prospects/{pid}/documents", files=[("files", ("b.pdf", broken, "application/pdf"))], headers=A
    )
    assert r.json()["results"][0]["status"] == "rejected", r.text
    assert client.get(f"/api/prospects/{pid}/documents", headers=A).json() == []
    assert not list((data_dir() / "storage").rglob(f"{hashlib.sha256(broken).hexdigest()}*"))


def test_erasing_a_prospect_with_hand_entries():
    pid = new_prospect("HAND-7")
    client.post(f"/api/prospects/{pid}/manual", json=POSITION, headers=A)
    r = client.delete(
        f"/api/prospects/{pid}",
        params={"confirm": "HAND-7", "reason": "prospect_request"},
        headers=S,
    )
    assert r.status_code == 200, r.text
