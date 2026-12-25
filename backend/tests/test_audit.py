"""Tamper-evident activity log: sign-ins, views, downloads, admin actions, and who may read it (SC-11.8).

SYNTHETIC data only.
"""

import inspect
import logging
import os
import re
import tempfile
import threading

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers
from fastapi.testclient import TestClient
from sqlalchemy import text

from pce import audit, auth
from pce.api import app

client = TestClient(app)
PW = "SYNTHETIC audit passphrase"
ANALYST = session_headers("audit-firm", "audit.analyst", "analyst")
VIEWER = session_headers("audit-firm", "audit.viewer", "viewer")
SENIOR = session_headers("audit-firm", "audit.senior", "senior")
ADMIN = session_headers("audit-firm", "audit.admin", "admin")
OTHER = session_headers("audit-other", "audit.othersenior", "senior")


def log(h: dict = VIEWER, **params) -> dict:
    r = client.get("/api/audit", params=params, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def check(h: dict = SENIOR) -> dict:
    r = client.get("/api/audit/check", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def actions(h: dict = VIEWER, **params) -> list[str]:
    return [e["action"] for e in log(h, **params)["events"]]


def test_sign_in_failure_sign_out_are_logged():
    auth.add_account("audit.person", PW, "audit-firm", ("analyst",))
    c = TestClient(app)
    assert (
        c.post(
            "/api/auth/login", json={"username": "audit.person", "password": "wrong password!"}
        ).status_code
        == 401
    )
    r = c.post("/api/auth/login", json={"username": "audit.person", "password": PW})
    assert r.status_code == 200
    c.post("/api/auth/logout", headers={"X-CSRF-Token": r.json()["csrf_token"]})
    got = actions(user="audit.person")
    assert got[:3] == ["auth.logout", "auth.login", "auth.login_failed"], got


def test_viewing_a_document_and_downloading_a_report_are_logged(statement_pdf):
    pid = client.post(
        "/api/prospects", json={"code": "AUD-1", "label": "SYNTHETIC", "domicile": "CH"}, headers=ANALYST
    ).json()["id"]
    up = client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
        headers=ANALYST,
    )
    did = up.json()["results"][0]["document_id"]
    assert client.get(f"/api/documents/{did}/file", headers=VIEWER).status_code == 200
    ev = log(user="audit.viewer", action="document.")["events"][0]
    assert (
        ev["action"] == "document.viewed"
        and ev["detail"] == {"document_id": did}
        and ev["prospect_id"] == pid
    )
    assert (ev["review"], ev["file"]) == ("AUD-1", "statement.pdf")
    # an administrator reads the log but not client data
    seen = client.get("/api/audit", params={"action": "document."}, headers=ADMIN).json()["events"][0]
    assert (seen["review"], seen["file"], seen["detail"]) == (
        None,
        None,
        {},
    )  # an upload carries the file name


def test_admin_viewer_and_senior_read_the_log_others_do_not():
    for h in (ADMIN, VIEWER, SENIOR):
        assert client.get("/api/audit", headers=h).status_code == 200
    assert client.get("/api/audit", headers=ANALYST).status_code == 403
    assert client.get("/api/audit/check", headers=ANALYST).status_code == 403
    assert "audit.viewed" in actions(ADMIN, action="audit.")  # reading the log is itself logged


def test_one_firm_never_sees_another_firms_events():
    client.post("/api/admin/users", json={"username": "audit.hire", "roles": ["viewer"]}, headers=ADMIN)
    assert any(e["action"] == "user.created" for e in log(ADMIN)["events"])
    other = log(OTHER)
    assert all(e["user"] == "audit.othersenior" for e in other["events"]), other["events"]


def test_tamper_check_finds_changed_inserted_and_deleted_rows():
    """Each tampering is done in a transaction that is rolled back, so the real log stays intact."""
    assert check()["ok"] is True
    newest = log(SENIOR)["events"][0]["id"]
    sql = {
        "changed after it was written": "UPDATE audit_event SET \"user\" = 'nobody' WHERE id = :i",
        "deleted": "DELETE FROM audit_event WHERE id = :i",
        "not written by the application": (
            'INSERT INTO audit_event (id, tenant_id, at, "user", action, detail) '
            "VALUES (:i + 1000, 'audit-firm', '2026-01-01', 'ghost', 'report.approved', '{}')"
        ),
    }
    for problem, stmt in sql.items():
        with auth.db()() as s:
            s.execute(text(stmt), {"i": newest})
            found = audit.verify(s, "audit-firm")
            s.rollback()
        assert found["ok"] is False, problem
        if problem == "deleted":
            assert found["deleted"] == 1
        else:
            event_id = newest + (1000 if problem.startswith("not") else 0)
            assert {"event_id": event_id, "problem": problem} in found["problems"]
    assert check()["ok"] is True


def test_download_is_logged_and_people_stay_within_the_firm():
    got = log(export=True, limit=500)
    assert "audit.viewer" in got["people"] and "audit.othersenior" not in got["people"]
    assert actions()[0] == "audit.exported"


def test_a_change_that_failed_is_not_reported_as_a_deleted_entry():
    """PostgreSQL uses up an id even when the transaction is rolled back (SC-11.41)."""
    for _ in range(2):
        with auth.db()() as s:
            audit.record(s, "audit-firm", "audit.viewer", "test.rolled_back")
            audit.record(s, "audit-firm", "audit.viewer", "test.rolled_back")
            s.flush()
            s.rollback()
    audit.log("audit-firm", "audit.viewer", "test.kept")
    assert check()["ok"] is True


def test_opening_a_client_is_logged_once_an_hour_per_person():
    pid = client.post("/api/prospects", json={"code": "AUD-2", "label": "SYNTHETIC"}, headers=ANALYST).json()[
        "id"
    ]
    for h in (ANALYST, ANALYST, VIEWER):
        assert client.get(f"/api/prospects/{pid}/analysis", headers=h).status_code == 200
    seen = [e["user"] for e in log(action="client.viewed")["events"] if e["prospect_id"] == pid]
    assert seen == ["audit.viewer", "audit.analyst"]


def test_contact_change_keeps_old_and_new_with_the_contact_and_only_names_fields_in_the_log():
    new = {"name": "SYNTHETIC Rossi", "email": "old@example.com"}
    cid = client.post("/api/crm/contacts", json=new, headers=ANALYST).json()["id"]
    change = {"email": "new@example.com", "name": "SYNTHETIC Rossi"}  # the name stays the same
    got = client.patch(f"/api/crm/contacts/{cid}", json=change, headers=ANALYST).json()
    assert got["activities"][0]["changes"] == [["email", "old@example.com", "new@example.com"]]
    assert got["activities"][0]["user"] == "audit.analyst"
    entry = log(action="crm.contact.updated")["events"][0]
    assert entry["detail"] == {"contact_id": cid, "fields": ["email"]}


LOGS_ELSEWHERE = {  # path: who writes the entry
    "/api/crm/demo/seed": "seed_demo: each SYNTHETIC client logs itself",
    "/api/prospects/{pid}/documents": "ingest, once the file is read",
    "/api/prospects/{pid}/approve": "score_review.decide",
    "/api/scan/page": "nothing: it changes and stores nothing; the saved scan logs itself as a document",
    "/api/settings": "settings.save",
    "/api/prospects/{pid}/team": "access.assign",
}


def _routes(routes):
    for r in routes:
        if getattr(r, "endpoint", None) and getattr(r, "methods", None):
            yield r
        inner = getattr(r, "original_router", r)
        yield from _routes(
            getattr(inner, "routes", []) if inner is not r or not hasattr(r, "endpoint") else []
        )


def test_every_route_that_changes_something_writes_a_log_entry():
    """A new route that forgets the history fails here."""
    silent, seen = [], 0
    for r in _routes(app.routes):
        if not r.methods - {"GET", "HEAD", "OPTIONS"} or not r.path.startswith("/api"):
            continue
        seen += 1
        source = inspect.getsource(r.endpoint)
        if not re.search(r"audit|log_event|record\(|erase_", source) and r.path not in LOGS_ELSEWHERE:
            silent.append(f"{r.methods} {r.path}")
    assert seen > 25 and not silent, silent


def test_request_log_drops_what_was_searched():
    rec = logging.LogRecord(
        "uvicorn.access",
        20,
        "",
        0,
        "%s %s %s %s %d",
        ("ip", "GET", "/api/crm/contacts?q=Rossi", "1.1", 200),
        None,
    )
    logging.getLogger("uvicorn.access").filter(rec)
    assert rec.getMessage() == "ip GET /api/crm/contacts 1.1 200"


def test_entries_written_during_the_check_are_not_called_tampering():
    stop = threading.Event()

    def write():
        while not stop.is_set():
            audit.log("audit-firm", "audit.viewer", "test.kept")

    t = threading.Thread(target=write)
    t.start()
    try:
        found = [check() for _ in range(25)]
    finally:
        stop.set()
        t.join()
    assert all(c["ok"] for c in found), [c["problems"] for c in found if not c["ok"]]
