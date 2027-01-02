"""SC-11.25: one document can be erased, a client's data can be exported, by a senior of the same firm only.
SYNTHETIC data only."""

import io
import json
import os
import tempfile
import zipfile
from pathlib import Path

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pytest
from conftest import session_headers, write_text_pdf
from fastapi.testclient import TestClient
from sqlalchemy import select

from pce import audit
from pce.api import SessionFactory, app
from pce.crm.models import Activity, Contact
from pce.db import AuditEvent, Document, FactRow, Position, Review

client = TestClient(app)
FIRM = "rights-firm"
SENIOR = session_headers(FIRM, "rights.senior", "senior")
ANALYST = session_headers(FIRM, "rights.analyst", "analyst")
VIEWER = session_headers(FIRM, "rights.viewer", "viewer")
ADMIN = session_headers(FIRM, "rights.admin", "admin")
MANAGER = session_headers(FIRM, "rights.rm", "relationship_manager")
OTHER = session_headers("rights-other", "rights.other", "senior")


@pytest.fixture
def cost_report_pdf(tmp_path: Path) -> Path:
    pdf = tmp_path / "costs-2025.pdf"
    write_text_pdf(pdf, [(72, 742, 14, "SYNTHETIC COST REPORT"), (72, 702, 12, "Management fee CHF 900.00")])
    return pdf


def review_with(code: str, *files: Path) -> int:
    body = {"code": code, "label": f"SYNTHETIC {code}", "domicile": "CH"}
    pid = client.post("/api/prospects", headers=ANALYST, json=body).json()["id"]
    up = [("files", (f.name, f.read_bytes(), "application/pdf")) for f in files]
    assert client.post(f"/api/prospects/{pid}/documents", headers=ANALYST, files=up).status_code == 200
    return pid


def docs_of(pid: int) -> list[dict]:
    return client.get(f"/api/prospects/{pid}/documents", headers=ANALYST).json()


def erase(did: int, headers: dict = SENIOR, reason: str = "uploaded_by_mistake"):
    return client.delete(f"/api/documents/{did}", headers=headers, params={"reason": reason})


def test_erasing_a_document_leaves_nothing_of_it_and_the_rest_untouched(statement_pdf, cost_report_pdf):
    pid = review_with("RIGHTS-1", statement_pdf, cost_report_pdf)
    twin = review_with("RIGHTS-2", statement_pdf)  # same bytes, same firm: one file on disk
    wrong = next(d for d in docs_of(pid) if d["filename"] == statement_pdf.name)
    facts = client.get(f"/api/documents/{wrong['id']}/facts", headers=ANALYST).json()
    ok = client.post(f"/api/facts/{facts[0]['id']}/review", headers=ANALYST, json={"action": "accept"})
    assert ok.status_code == 200
    with SessionFactory() as db:
        path = db.get(Document, wrong["id"]).storage_path
        checked = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "fact.accept").order_by(AuditEvent.id)
        ).all()[-1]
        assert checked.detail == {
            "fact_id": facts[0]["id"],
            "document_id": wrong["id"],
        }  # ids, no client text

    r = erase(wrong["id"])
    assert r.status_code == 200, r.text
    assert r.json() == {"facts": len(facts), "reviews": 1, "files_removed": 0}
    assert Path(path).exists()  # RIGHTS-2 still uses it
    assert [d["filename"] for d in docs_of(pid)] == [cost_report_pdf.name]
    ids = {f["id"] for f in facts}
    with SessionFactory() as db:
        assert not db.scalars(select(FactRow).where(FactRow.document_id == wrong["id"])).all()
        assert not db.scalars(select(Review).where(Review.fact_id.in_(ids))).all()
        assert not db.scalars(select(Position).where(Position.fact_id.in_(ids))).all()
        log = db.scalars(
            select(AuditEvent).where(AuditEvent.prospect_id == pid).order_by(AuditEvent.id)
        ).all()
        assert statement_pdf.name not in str([e.detail for e in log])
        assert any(
            e.detail.get("filename") == cost_report_pdf.name for e in log
        )  # the other one stays logged
        assert log[-1].action == "document.erased"
        assert audit.verify(db, FIRM)["ok"] is True
    assert client.get(f"/api/prospects/{pid}/analysis", headers=ANALYST).status_code == 200

    assert erase(docs_of(twin)[0]["id"]).json()["files_removed"] == 1
    assert not Path(path).exists()
    # erasing the review also removes the document.erased entry: its gaps must stay explained
    whole = {"confirm": "RIGHTS-1", "reason": "prospect_request"}
    assert client.delete(f"/api/prospects/{pid}", headers=SENIOR, params=whole).status_code == 200
    with SessionFactory() as db:
        assert audit.verify(db, FIRM)["ok"] is True


def test_the_export_holds_this_client_only_and_no_internal_figures(statement_pdf, cost_report_pdf):
    pid = review_with("RIGHTS-3", statement_pdf)
    review_with("RIGHTS-4", cost_report_pdf)
    with SessionFactory() as db:
        k = Contact(
            tenant_id=FIRM, name="SYNTHETIC Export Person", owner="rights.rm", prospect_id=pid, notes="N1"
        )
        db.add_all([k, Contact(tenant_id=FIRM, name="SYNTHETIC Stranger", owner="rights.rm")])
        db.flush()
        db.add(
            Activity(tenant_id=FIRM, contact_id=k.id, kind="note", summary="SYNTHETIC call", user="rights.rm")
        )
        db.commit()
    r = client.get(f"/api/prospects/{pid}/export", headers=SENIOR)
    assert r.status_code == 200 and "RIGHTS-3" in r.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(r.content))
    originals = [n for n in z.namelist() if n.startswith("documents/")]
    assert len(originals) == 1 and z.read(originals[0]) == statement_pdf.read_bytes()
    text = z.read("client-data.json").decode()
    data = json.loads(text)
    assert data["contacts"][0]["name"] == "SYNTHETIC Export Person"
    assert data["documents"][0]["file"] == originals[0] and data["documents"][0]["values"]
    assert data["cost_result"]["current"]
    written = z.read("check-before-sending.json").decode()
    assert "SYNTHETIC call" in written and "SYNTHETIC call" not in text  # a person decides on these
    for never in ("Stranger", "RIGHTS-4", cost_report_pdf.name, "margin", "servicing", "rights.", "internal"):
        assert never not in text + written, never
    with SessionFactory() as db:
        last = db.scalars(
            select(AuditEvent).where(AuditEvent.prospect_id == pid).order_by(AuditEvent.id)
        ).all()[-1]
    assert last.action == "client.exported"


@pytest.mark.parametrize("who", [ANALYST, VIEWER, ADMIN, MANAGER])
def test_only_a_senior_may(who, statement_pdf):
    pid = review_with(f"RIGHTS-{id(who)}", statement_pdf)
    did = docs_of(pid)[0]["id"]
    assert erase(did, who).status_code == 403
    assert client.get(f"/api/prospects/{pid}/export", headers=who).status_code == 403
    assert erase(did, OTHER).status_code == 404
    assert client.get(f"/api/prospects/{pid}/export", headers=OTHER).status_code == 404
    assert erase(did, SENIOR, "SYNTHETIC Name asked").status_code == 422  # no free text in the kept entry
    assert len(docs_of(pid)) == 1


def test_the_interface_learns_what_each_role_may_do():
    me = client.get("/api/auth/me", headers=VIEWER).json()
    assert "data.read" in me["permissions"]["viewer"] and "data.write" not in me["permissions"]["viewer"]
