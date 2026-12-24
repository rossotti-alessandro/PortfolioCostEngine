"""API request budgets per person and per address (SC-11.19)."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pytest
from fastapi.testclient import TestClient

from pce import auth, security
from pce.api import app

PW = "a long enough test password"
auth.add_account("rl.one", PW, "rl-firm", ("analyst",))
auth.add_account("rl.two", PW, "rl-firm", ("analyst",))


@pytest.fixture(autouse=True)
def _small_budgets(monkeypatch):
    monkeypatch.setattr(security, "RATE_SCALE", 1.0)
    monkeypatch.setattr(
        security,
        "RATE_LIMITS",
        {**security.RATE_LIMITS, "address": (40, 60.0), "person": (5, 60.0), "upload": (2, 3600.0)},
    )
    security._BUCKETS.clear()
    for t in (auth.PER_CLIENT, auth.PER_USER):
        t._hits.clear()
    yield
    security._BUCKETS.clear()


def login(user: str) -> tuple[TestClient, dict]:
    c = TestClient(app)
    r = c.post("/api/auth/login", json={"username": user, "password": PW})
    assert r.status_code == 200, r.text
    return c, {security.CSRF_HEADER: r.json()["csrf_token"]}


def test_person_budget_then_429_with_retry_after_and_others_unaffected():
    one, _ = login("rl.one")
    codes = [one.get("/api/prospects").status_code for _ in range(7)]
    assert codes[:5] == [200] * 5
    r = one.get("/api/prospects")
    assert r.status_code == 429 and int(r.headers["Retry-After"]) >= 1
    two, _ = login("rl.two")
    assert two.get("/api/prospects").status_code == 200


def test_uploads_have_their_own_smaller_budget():
    c, h = login("rl.one")
    pid = c.post("/api/prospects", json={"code": "RL-1", "label": "SYNTHETIC rate limit"}, headers=h).json()[
        "id"
    ]
    pdf = ("x.pdf", b"%PDF-1.4 not really", "application/pdf")
    codes = [
        c.post(f"/api/prospects/{pid}/documents", files={"files": pdf}, headers=h).status_code
        for _ in range(3)
    ]
    assert codes[2] == 429 and codes[0] != 429 and codes[1] != 429


def test_address_budget_counts_unauthenticated_calls():
    anon = TestClient(app)
    codes = [anon.get("/api/health").status_code for _ in range(41)]
    assert codes[:40] == [200] * 40 and codes[40] == 429


def test_scale_zero_turns_budgets_off(monkeypatch):
    monkeypatch.setattr(security, "RATE_SCALE", 0.0)
    anon = TestClient(app)
    assert all(anon.get("/api/health").status_code == 200 for _ in range(60))
