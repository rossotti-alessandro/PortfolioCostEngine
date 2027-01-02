"""Erase a prospect and everything derived from it (SC-11.11): seniors only, one log entry stays, and the
tamper check still passes. SYNTHETIC data only."""

import os
import tempfile
from pathlib import Path

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers
from fastapi.testclient import TestClient
from sqlalchemy import select

from pce import api, audit, copy_database, erasure
from pce.api import SessionFactory, app
from pce.crm.models import Activity, Contact
from pce.db import AuditEvent, Document, FactRow, Prospect, data_dir, make_session_factory

client = TestClient(app)
SENIOR = session_headers("del-firm", "del.senior", "senior")
ANALYST = session_headers("del-firm", "del.analyst", "analyst")
VIEWER = session_headers("del-firm", "del.viewer", "viewer")
ADMIN = session_headers("del-firm", "del.admin", "admin")
OTHER = session_headers("del-other", "del.other", "senior")


def prospect_with_doc(code: str, pdf: Path) -> tuple[int, str]:
    r = client.post(
        "/api/prospects", headers=SENIOR, json={"code": code, "label": "SYNTHETIC", "domicile": "CH"}
    )
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    up = client.post(
        f"/api/prospects/{pid}/documents",
        headers=SENIOR,
        files=[("files", ("statement.pdf", pdf.read_bytes(), "application/pdf"))],
    )
    assert up.status_code == 200, up.text
    with SessionFactory() as db:
        path = db.scalar(select(Document.storage_path).where(Document.prospect_id == pid))
    return pid, path


def erase(pid: int, code: str, headers: dict = SENIOR, **params):
    return client.delete(
        f"/api/prospects/{pid}",
        headers=headers,
        params={"confirm": code, "reason": "prospect_request", **params},
    )


def test_erasure_removes_every_row_and_the_file_and_keeps_one_log_entry(statement_pdf):
    pid, path = prospect_with_doc("DEL-1", statement_pdf)
    keep, _ = prospect_with_doc("DEL-2", statement_pdf)  # same file, same firm: shared on disk
    with SessionFactory() as db:
        k = Contact(tenant_id="del-firm", name="SYNTHETIC Person", owner="del.senior", prospect_id=pid)
        db.add(k)
        db.flush()
        db.add(Activity(tenant_id="del-firm", contact_id=k.id, kind="note", summary="SYNTHETIC", user="u"))
        db.commit()
    assert erase(pid, "WRONG").status_code == 400

    r = erase(pid, "DEL-1", erase_contact="true")
    assert r.status_code == 200, r.text
    assert r.json()["documents"] == 1 and r.json()["contacts_deleted"] == 1
    assert Path(path).exists()  # still used by DEL-2
    with SessionFactory() as db:
        assert db.get(Prospect, pid) is None
        assert not db.scalars(select(Document).where(Document.prospect_id == pid)).all()
        assert not db.scalars(select(AuditEvent).where(AuditEvent.prospect_id == pid)).all()
        assert not db.scalars(select(Contact).where(Contact.name == "SYNTHETIC Person")).all()
        assert not db.scalars(select(Activity).where(Activity.summary == "SYNTHETIC")).all()
        doc_ids = db.scalars(select(Document.id)).all()
        assert all(f.document_id in doc_ids for f in db.scalars(select(FactRow)))
        log = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "prospect.erased").order_by(AuditEvent.id)
        ).all()[-1]
        check = audit.verify(db, "del-firm")
    assert log.prospect_id is None and "DEL-1" not in str(log.detail) and "statement" not in str(log.detail)
    assert check["ok"] is True, check  # the gaps were made by the application and are listed in its entry
    assert client.get(f"/api/prospects/{pid}", headers=SENIOR).status_code == 404

    assert erase(keep, "DEL-2").json()["files_removed"] == 1
    assert not Path(path).exists()  # last user gone: the original is deleted


def test_only_a_senior_of_the_same_firm_can_erase(statement_pdf):
    pid, path = prospect_with_doc("DEL-3", statement_pdf)
    for h in (ANALYST, VIEWER, ADMIN):
        assert erase(pid, "DEL-3", headers=h).status_code == 403
    assert erase(pid, "DEL-3", headers=OTHER).status_code == 404
    assert client.get(f"/api/prospects/{pid}", headers=SENIOR).status_code == 200 and Path(path).exists()
    bad_reason = client.delete(
        f"/api/prospects/{pid}", headers=SENIOR, params={"confirm": "DEL-3", "reason": "SYNTHETIC Name asked"}
    )
    assert bad_reason.status_code == 422  # free text could carry a name into the kept log entry


def test_a_restored_backup_forgets_the_client_again(statement_pdf, tmp_path):
    gone, _ = prospect_with_doc("DEL-4", statement_pdf)
    keep, _ = prospect_with_doc("DEL-5", statement_pdf)
    did = client.get(f"/api/prospects/{keep}/documents", headers=SENIOR).json()[0]["id"]
    copy = tmp_path / "backup.sqlite"
    copy_database.copy(os.environ["PCE_DATABASE_URL"], f"sqlite:///{copy}")
    assert erase(gone, "DEL-4").status_code == 200
    r = client.delete(f"/api/documents/{did}", headers=SENIOR, params={"reason": "uploaded_by_mistake"})
    assert r.status_code == 200
    ledger = erasure.ledger_path()
    assert "DEL-4" not in ledger.read_text() and "SYNTHETIC" not in ledger.read_text()

    with make_session_factory(f"sqlite:///{copy}")() as db:
        assert db.get(Prospect, gone) and db.get(Document, did)  # the backup still has both
        assert erasure.replay(db, ledger) == 2
        assert db.get(Prospect, gone) is None and db.get(Document, did) is None
        assert db.get(Prospect, keep)
        assert erasure.replay(db, ledger) == 0  # running it twice changes nothing
        # a new client that got an old row id is not the one that was erased
        db.add(Prospect(id=gone, tenant_id="del-firm", code="NEW", label="SYNTHETIC", created_at="2099"))
        db.commit()
        assert erasure.replay(db, ledger) == 0 and db.get(Prospect, gone)


def test_a_client_added_right_after_a_deletion_with_the_same_id_survives_a_restore():
    for n in range(5):  # without a delay: same second
        pid = client.post(
            "/api/prospects",
            headers=SENIOR,
            json={"code": f"DEL-6{n}", "label": "SYNTHETIC", "domicile": "CH"},
        ).json()["id"]
        assert erase(pid, f"DEL-6{n}").status_code == 200
        with SessionFactory() as db:
            db.add(Prospect(id=pid, tenant_id="del-firm", code=f"DEL-7{n}", label="SYNTHETIC"))
            db.commit()
            assert erasure.replay(db, erasure.ledger_path()) == 0 and db.get(Prospect, pid)
            db.delete(db.get(Prospect, pid))  # PostgreSQL: the id must not stay taken
            db.commit()


def test_a_refused_file_leaves_nothing_on_disk(monkeypatch, statement_pdf):
    monkeypatch.setattr(api.documents, "extract", lambda *_: (_ for _ in ()).throw(ValueError("unreadable")))
    pid = client.post(
        "/api/prospects", headers=OTHER, json={"code": "BAD-1", "label": "SYNTHETIC", "domicile": "CH"}
    ).json()["id"]
    up = client.post(
        f"/api/prospects/{pid}/documents",
        headers=OTHER,
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
    )
    assert up.json()["results"][0]["status"] == "rejected"
    assert not [f for f in (data_dir() / "storage" / "del-other").rglob("*") if f.is_file()]
