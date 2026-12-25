"""Error alerts and the readiness check (SC-11.20).

Named to sort after test_api.py, which re-points PCE_DATABASE_URL at import; importing pce.api earlier would
leave the API and auth.db() on two different databases.
"""

import json
import os
import tempfile
from datetime import UTC, datetime, timedelta

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import httpx
import pytest
from fastapi.testclient import TestClient

from pce import alerts, api, egress, monitor
from pce.api import app
from pce.db import UploadJob, data_dir

REAL_SEND = alerts._send
CLIENT_TEXT = "SYNTHETIC client Mario Rossi CH93 0076 2011 6238 5295 7"


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    alerts._last_sent.clear()
    alerts._held.clear()
    (data_dir() / "errors.jsonl").unlink(missing_ok=True)
    sent: list[str] = []
    monkeypatch.setattr(alerts, "_send", lambda text: sent.append(text))
    return sent


def lines() -> list[dict]:
    p = data_dir() / "errors.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


@app.get("/api/test-boom-public")
def _boom() -> dict:
    raise ValueError(CLIENT_TEXT)


def test_route_error_is_logged_without_request_data_and_answers_500(monkeypatch, _fresh):
    from pce import security

    monkeypatch.setattr(security, "PUBLIC_API", security.PUBLIC_API | {"/api/test-boom-public"})
    c = TestClient(app, raise_server_exceptions=False)
    r = c.get("/api/test-boom-public?iban=CH9300762011623852957")
    assert r.status_code == 500
    got = lines()
    assert got == [
        {"at": got[0]["at"], "kind": "server error", "where": "/api/test-boom-public", "error": "ValueError"}
    ]
    assert "Rossi" not in (data_dir() / "errors.jsonl").read_text()
    assert len(_fresh) == 1 and "Rossi" not in _fresh[0]


def test_one_message_per_kind_per_cooldown(_fresh):
    assert alerts.record("server error", "/x", "KeyError", now=1000)
    assert not alerts.record("server error", "/x", "KeyError", now=1100)
    assert not alerts.record("server error", "/x", "KeyError", now=1200)
    assert alerts.record("server error", "/y", "KeyError", now=1300)
    assert alerts.record("server error", "/x", "KeyError", now=1000 + alerts.COOLDOWN_S + 1)
    assert len(_fresh) == 3 and "+2 more" in _fresh[2]
    assert len(lines()) == 5


def test_webhook_goes_through_egress_and_pii_block(monkeypatch):
    monkeypatch.setenv("PCE_ALERT_WEBHOOK", "https://hooks.example.test/abc")
    seen: list[httpx.Request] = []
    transport = httpx.MockTransport(lambda req: (seen.append(req), httpx.Response(200))[1])
    real = egress.client
    monkeypatch.setattr(egress, "client", lambda **kw: real(transport=transport, **kw))
    send = REAL_SEND  # the fixture stubs alerts._send
    send("FeeLens server error: KeyError at /api/x")
    assert len(seen) == 1 and seen[0].url.host == "hooks.example.test"
    send(f"leak {CLIENT_TEXT}")
    assert len(seen) == 1  # refused before sending: personal data in the body


def test_logged_errors_from_pce_modules_become_alerts(_fresh):
    import logging

    logging.getLogger("pce.extraction.documents").error("reading failed for %s", CLIENT_TEXT)
    assert lines()[-1]["where"] == "pce.extraction.documents" and "Rossi" not in json.dumps(lines())


def test_ready_flags_a_stuck_reading_job(_fresh):
    c = TestClient(app)
    r = c.get("/api/health/ready")
    assert r.json()["checks"]["database"] is True
    with api.SessionFactory() as db:
        db.add(
            UploadJob(
                tenant_id="t",
                prospect_id=1,
                filename="x.pdf",
                path="/nowhere",
                status="running",
                created_by="u",
                role="analyst",
                created_at="2000-01-01T00:00:00+00:00",
            )
        )
        db.commit()
    r = c.get("/api/health/ready")
    assert r.status_code == 503 and r.json()["checks"]["reading_queue"] is False
    assert any(x["where"] == "reading_queue" for x in lines())
    with api.SessionFactory() as db:
        db.query(UploadJob).delete()
        db.commit()


def test_ready_is_503_when_the_database_is_down(monkeypatch):
    def broken():
        raise RuntimeError("database down")

    monkeypatch.setattr(api, "SessionFactory", broken)
    r = TestClient(app).get("/api/health/ready")
    assert r.status_code == 503 and r.json()["checks"]["database"] is False


def test_watcher_tells_once_when_a_check_fails_and_again_after_it_was_fixed(_fresh):
    monitor._told.clear()
    (data_dir() / "last-backup").unlink(missing_ok=True)
    down, fine = (lambda: {"disk": False}), (lambda: {"disk": True})
    assert monitor.check(down, now=0) == ["disk"]
    assert monitor.check(down, now=900) == []
    assert monitor.check(down, now=90_000) == ["disk"]  # a daily reminder
    assert monitor.check(fine, now=91_000) == []
    assert monitor.check(down, now=92_000) == ["disk"]
    assert len(_fresh) == 3


def test_a_missed_nightly_backup_is_reported(_fresh):
    monitor._told.clear()
    mark = data_dir() / "last-backup"
    now = datetime(2026, 12, 25, 12, tzinfo=UTC)
    try:
        mark.write_text((now - timedelta(hours=10)).isoformat() + "\n")
        assert monitor.check(dict, now=now.timestamp()) == []
        mark.write_text((now - timedelta(hours=37)).isoformat())
        assert monitor.check(dict, now=now.timestamp()) == ["backup"]
        assert "backup" in _fresh[0]
    finally:
        mark.unlink()


def test_numbers_count_recent_errors_and_name_no_client():
    old = {"at": "2020-01-01T00:00:00+00:00", "kind": "x", "where": "y", "error": ""}
    (data_dir() / "errors.jsonl").write_text(json.dumps(old) + "\n")
    alerts.record("server error", "/api/x", "ValueError")
    monitor._times.clear()
    for s in [0.1] * 95 + [9.0] * 5:
        monitor.answered("GET /api/x", s)
    with api.SessionFactory() as db:
        n = monitor.numbers(db)
    monitor._times.clear()
    assert n.errors_24h == 1 and n.response_s > monitor.SLOW_S and n.backup_at is None
