"""A senior approves a client's score or sends it back with a reason (SC-8.58). SYNTHETIC data only."""

import pytest
from conftest import session_headers
from fastapi.testclient import TestClient

from pce.api import app

client = TestClient(app)
ANNA = session_headers("score-firm", "sr.anna", "analyst")
SENIOR = session_headers("score-firm", "sr.senior", "senior")
OTHER = session_headers("score-other", "sr.other", "senior")


@pytest.fixture
def pid(statement_pdf):
    r = client.post("/api/prospects", json={"code": "SR-1", "label": "SYNTHETIC score client"}, headers=ANNA)
    if r.status_code == 409:
        return client.get("/api/prospects", headers=ANNA).json()[0]["id"]
    new = r.json()["id"]
    files = [("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))]
    assert client.post(f"/api/prospects/{new}/documents", files=files, headers=ANNA).status_code == 200
    return new


def decide(pid, headers=SENIOR, **body):
    return client.post(f"/api/prospects/{pid}/approve", json=body, headers=headers)


def state(pid):
    a = client.get(f"/api/prospects/{pid}/analysis", headers=ANNA).json()
    s = client.get("/api/prospects", headers=ANNA).json()[0]["summary"]
    assert s["approved"] == a["approval"]["valid"] and s["returned"] == a["approval"]["open"]
    return a, a["approval"]


def test_sent_back_until_someone_works_on_it_then_approved(pid):
    assert decide(pid, ANNA, decision="returned", note="x").status_code == 403
    assert decide(pid, OTHER, decision="returned", note="x").status_code == 404
    assert decide(pid, decision="returned", note="  ").status_code == 422
    assert decide(pid, decision="returned", note="SYNTHETIC: confirm the custody fee").status_code == 200
    a, d = state(pid)
    assert (d["open"], d["valid"], d["user"]) == (True, False, "sr.senior")
    assert d["note"] == "SYNTHETIC: confirm the custody fee"
    assert (d["score"], d["verdict"], d["cost_known"]) == (
        a["scorecard"]["confidence"]["score"],
        a["scorecard"]["verdict"]["status"],
        None,  # the statement shows no cost: unknown, not zero
    )
    # looking changes nothing, work does
    did = client.get(f"/api/prospects/{pid}/documents", headers=ANNA).json()[0]["id"]
    client.get(f"/api/documents/{did}/pages/1", headers=ANNA)
    assert state(pid)[1]["open"]
    fid = client.get(f"/api/documents/{did}/facts", headers=ANNA).json()[0]["id"]
    assert client.post(f"/api/facts/{fid}/review", json={"action": "accept"}, headers=ANNA).status_code == 200
    assert not state(pid)[1]["open"]

    assert state(pid)[0]["scorecard"]["verdict"]["status"] != "ready"
    assert "open points" in decide(pid).json()["detail"]  # not ready: approving needs words
    assert decide(pid, note="SYNTHETIC: agreed with the client").status_code == 200
    d = state(pid)[1]
    assert (d["decision"], d["valid"], d["open"]) == ("approved", True, False)


def test_a_client_sent_back_after_approval_is_no_longer_approved(pid):
    assert decide(pid, note="SYNTHETIC").status_code == 200
    assert decide(pid, decision="returned", note="SYNTHETIC: wrong proposal").status_code == 200
    assert not state(pid)[1]["valid"]
    log = client.get("/api/audit?action=report.returned", headers=SENIOR).json()["events"][0]["detail"]
    assert set(log) == {"snapshot", "score", "verdict"}  # the reason is not in the log
