"""SC-11.42: with "assigned clients only" on, a person opens their own clients and no other. SYNTHETIC."""

import re

import pytest
from conftest import session_headers
from fastapi.testclient import TestClient

from pce.api import SessionFactory, app
from pce.db import UserAccount
from pce.settings import Settings

client = TestClient(app)
ANNA = session_headers("acc-firm", "acc.anna", "analyst")
BEN = session_headers("acc-firm", "acc.ben", "relationship_manager")
SENIOR = session_headers("acc-firm", "acc.senior", "senior")
VIEWER = session_headers("acc-firm", "acc.viewer", "viewer")
OTHER = session_headers("acc-other", "acc.other", "senior")


def limit(on: bool) -> None:
    body = Settings(client_access="assigned" if on else "firm").model_dump(mode="json")
    assert client.put("/api/settings", json=body, headers=SENIOR).status_code == 200


def codes(h: dict) -> set[str]:
    return {p["code"] for p in client.get("/api/prospects", headers=h).json()}


@pytest.fixture(scope="module")
def ids(tmp_path_factory) -> dict:
    """Anna's client with a document and a value; both people exist as accounts."""
    from conftest import FEE_LINE, write_text_pdf

    with SessionFactory() as db:
        for name, role in (
            ("acc.anna", "analyst"),
            ("acc.ben", "relationship_manager"),
            ("acc.senior", "senior"),
        ):
            db.add(UserAccount(tenant_id="acc-firm", username=name, password_hash="x", roles=[role]))  # noqa: S106
        db.commit()
    pdf = tmp_path_factory.mktemp("acc") / "statement.pdf"
    write_text_pdf(pdf, [(72, 742, 14, "SYNTHETIC DEMO STATEMENT"), (72, 702, 12, FEE_LINE)])
    body = {"code": "ACC-1", "label": "SYNTHETIC", "domicile": "CH"}
    pid = client.post("/api/prospects", json=body, headers=ANNA).json()["id"]
    files = [("files", ("statement.pdf", pdf.read_bytes(), "application/pdf"))]
    assert client.post(f"/api/prospects/{pid}/documents", files=files, headers=ANNA).status_code == 200
    did = client.get(f"/api/prospects/{pid}/documents", headers=ANNA).json()[0]["id"]
    fid = client.get(f"/api/documents/{did}/facts", headers=ANNA).json()[0]["id"]
    contact = {"name": "SYNTHETIC Rossi", "owner": "acc.anna"}
    cid = client.post("/api/crm/contacts", json=contact, headers=ANNA).json()["id"]
    r = client.post(f"/api/crm/contacts/{cid}/cost-review", json={"prospect_id": pid}, headers=ANNA)
    assert r.status_code == 200, r.text
    return {"pid": pid, "did": did, "fid": fid, "cid": cid}


def test_every_client_route_answers_404_to_a_person_who_is_not_assigned(ids):
    """Walks all routes, so a new one that forgets the check fails here."""
    assert "ACC-1" in codes(BEN)  # the default: everyone in the firm sees every client
    limit(True)
    try:
        assert codes(BEN) == set() and codes(ANNA) == codes(SENIOR) == codes(VIEWER) == {"ACC-1"}
        assert client.get("/api/firm/stats", headers=BEN).json()["reviews"]["analysed"] == 0
        assert client.get("/api/crm/contacts", headers=BEN).json() == []
        assert client.get("/api/crm/funnel", headers=BEN).json()["owners"] == []
        bodies = {  # valid ones, so the answer is about access and not about the body
            "documents": {"files": [("files", ("a.pdf", b"%PDF-1.4", "application/pdf"))]},
            "manual": {
                "json": {"kind": "position", "institution": "B", "label": "x", "amount": "1", "source": "abc"}
            },
            "ask": {"json": {"question": "What is the custody fee?"}},
            "review": {"json": {"action": "accept"}},
            "letter.pdf": {"json": {"institution": "B", "keys": ["k"], "items": ["i"]}},
            "stage": {"json": {"to_stage": "qualified"}},
            "activities": {"json": {"summary": "x"}},
            "{key}": {"json": {"status": "sent"}},
            "currency": {"json": {"currency": "EUR"}},
            "report-options": {"json": {"sections": None, "note": ""}},
            "columns": {"json": {"columns": [{"left": 0, "right": 1, "role": r} for r in ("name", "value")]}},
            "{did}": {"json": {"doc_type": "cost_report"}},
        }
        checked = 0
        for path, item in client.get("/openapi.json", headers=SENIOR).json()["paths"].items():
            if not re.search(r"\{(pid|did|fid|cid)\}", path):
                continue
            url = path.replace("{key}", "k").replace("{number}", "1")
            for name, value in ids.items():
                url = url.replace(f"{{{name}}}", str(value))
            for method in item:
                sent = {} if method in ("get", "delete") else bodies.get(path.rsplit("/", 1)[1], {"json": {}})
                r = client.request(method, url, headers=BEN, **sent)
                senior_only = (
                    r.status_code == 403 and re.search(r"approve|/team|/export", path)
                ) or method == "delete"
                assert senior_only or r.status_code == 404, (method, path, r.status_code, r.text[:200])
                checked += 1
        assert checked > 30
    finally:
        limit(False)


def test_a_senior_assigns_people_and_it_is_logged(ids):
    url = f"/api/prospects/{ids['pid']}/team"
    limit(True)
    try:
        for h in (ANNA, VIEWER):
            assert client.put(url, json={"usernames": ["acc.ben"]}, headers=h).status_code == 403
        assert client.put(url, json={"usernames": ["acc.ben"]}, headers=OTHER).status_code == 404
        assert client.put(url, json={"usernames": ["acc.other"]}, headers=SENIOR).status_code == 422
        people = client.get(url, headers=SENIOR).json()["people"]
        assert [(p["username"], p["assigned"]) for p in people] == [("acc.anna", True), ("acc.ben", False)]

        assert client.put(url, json={"usernames": ["acc.ben"]}, headers=SENIOR).status_code == 200
        assert codes(BEN) == {"ACC-1"} and codes(ANNA) == set()
        assert client.get(f"/api/prospects/{ids['pid']}/analysis", headers=BEN).json()["scorecard"]
        # Anna still owns the CRM record: she keeps the contact, not the client's figures
        assert [k["id"] for k in client.get("/api/crm/contacts", headers=ANNA).json()] == [ids["cid"]]
        log = client.get("/api/audit?action=client.assigned", headers=SENIOR).json()["events"][0]
        assert log["detail"] == {"added": ["acc.ben"], "removed": ["acc.anna"]}

        client.put(url, json={"usernames": []}, headers=SENIOR)
        assert client.get("/api/prospects", headers=SENIOR).json()[0]["unassigned"] is True
    finally:
        limit(False)
    assert client.get("/api/prospects", headers=SENIOR).json()[0]["unassigned"] is False
