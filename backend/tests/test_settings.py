"""Firm settings (SC-11.17): defaults keep behaviour, who may change them, per firm, logged. SYNTHETIC."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers
from fastapi.testclient import TestClient

from pce import system_status
from pce.api import app
from pce.report_options import ReportOptions

client = TestClient(app)
ANALYST = session_headers("set-firm", "set.analyst", "analyst")
VIEWER = session_headers("set-firm", "set.viewer", "viewer")
SENIOR = session_headers("set-firm", "set.senior", "senior")
ADMIN = session_headers("set-firm", "set.admin", "admin")
OTHER = session_headers("set-other", "set.other", "senior")
DEFAULTS = {
    "review_policy": "balanced",
    "review_above_chf": None,
    "possible_costs": True,
    "four_eyes": True,
    "report": ReportOptions().model_dump(),
}


def test_defaults_are_todays_behaviour_and_every_role_reads_them():
    for h in (ANALYST, VIEWER, ADMIN):
        assert client.get("/api/settings", headers=h).json() == DEFAULTS


def test_only_senior_and_admin_change_settings_per_firm_and_logged():
    body = {"review_policy": "strict", "review_above_chf": "5000", "four_eyes": True}
    for h in (ANALYST, VIEWER):
        assert client.put("/api/settings", json=body, headers=h).status_code == 403
    r = client.put("/api/settings", json=body, headers=ADMIN)
    assert r.status_code == 200 and r.json()["review_above_chf"] == "5000"
    assert client.get("/api/settings", headers=ANALYST).json()["review_policy"] == "strict"
    assert client.get("/api/settings", headers=OTHER).json() == DEFAULTS  # another firm is untouched
    log = client.get("/api/audit?action=settings.changed", headers=ADMIN).json()["events"]
    assert log[0]["detail"]["before"]["review_policy"] == "balanced"
    assert log[0]["detail"]["after"]["review_policy"] == "strict"
    assert client.put("/api/settings", json=DEFAULTS, headers=SENIOR).status_code == 200


def test_bad_values_are_refused():
    for bad in (
        {**DEFAULTS, "review_policy": "auto-accept-everything"},
        {**DEFAULTS, "review_above_chf": "-1"},
        {**DEFAULTS, "unknown_switch": True},
    ):
        assert client.put("/api/settings", json=bad, headers=SENIOR).status_code == 422


def test_four_eyes_off_lets_the_preparer_approve(statement_pdf):
    r = client.post(
        "/api/prospects", json={"code": "SET-4E", "label": "SYNTHETIC", "domicile": "CH"}, headers=SENIOR
    )
    pid = r.json()["id"]
    up = client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
        headers=SENIOR,
    )
    assert up.status_code == 200, up.text
    assert client.post(f"/api/prospects/{pid}/approve", json={}, headers=SENIOR).status_code == 403
    client.put("/api/settings", json={**DEFAULTS, "four_eyes": False}, headers=SENIOR)
    try:
        assert client.post(f"/api/prospects/{pid}/approve", json={}, headers=SENIOR).status_code == 200
    finally:
        client.put("/api/settings", json=DEFAULTS, headers=SENIOR)


def test_possible_costs_off_hides_the_range_and_never_moves_the_total(statement_pdf):
    pid = client.post(
        "/api/prospects", json={"code": "SET-PC", "label": "SYNTHETIC", "domicile": "CH"}, headers=SENIOR
    ).json()["id"]
    client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
        headers=SENIOR,
    )
    on = client.get(f"/api/prospects/{pid}/analysis", headers=SENIOR).json()
    assert "possible_costs" in on
    client.put("/api/settings", json={**DEFAULTS, "possible_costs": False}, headers=SENIOR)
    try:
        off = client.get(f"/api/prospects/{pid}/analysis", headers=SENIOR).json()
    finally:
        client.put("/api/settings", json=DEFAULTS, headers=SENIOR)
    assert off["possible_costs"] is None
    assert off["current"]["total_known"] == on["current"]["total_known"]


def test_server_status_is_for_senior_and_admin_and_follows_the_environment(monkeypatch):
    secrets = {
        "PCE_ALERT_WEBHOOK": "https://hooks.example.test/T0/secret-token",
        "PCE_CLAMD": "scanner.internal:3310",
        "PCE_RETENTION_DAYS": "90",
        "PCE_ALLOW_EXTERNAL_AI": "true",
    }
    for h in (ANALYST, VIEWER):
        assert client.get("/api/settings/status", headers=h).status_code == 403

    def states() -> dict:
        r = client.get("/api/settings/status", headers=SENIOR)
        assert r.status_code == 200, r.text
        return {i["key"]: i for g in ("health", "protection", "privacy", "reading") for i in r.json()[g]}

    for k in (*secrets, "PCE_REQUIRE_MFA"):
        monkeypatch.delenv(k, raising=False)
    s = states()
    assert s["external_ai"]["state"] == "off"
    for k in ("two_step_required", "virus_scan", "error_alerts", "retention"):
        assert s[k]["state"] == "attention", k
    assert client.get("/api/health").json()["external_ai"] is False

    for k, v in secrets.items():
        monkeypatch.setenv(k, v)
    s = states()
    assert s["external_ai"]["state"] == "attention"
    assert s["retention"] == {"key": "retention", "state": "on", "value": "90"}
    for k in ("virus_scan", "error_alerts"):
        assert s[k]["state"] == "on", k
    text = client.get("/api/settings/status", headers=ADMIN).text
    assert not any(x in text for x in ("secret-token", "hooks.example", "scanner.internal", "/"))
    assert client.get("/api/health").json()["external_ai"] is True
    monkeypatch.setenv("PCE_REQUIRE_MFA", "1")
    assert system_status.report({"database": False}).protection[0].state == "on"
    assert system_status.report({"database": False}).health[0].state == "attention"
