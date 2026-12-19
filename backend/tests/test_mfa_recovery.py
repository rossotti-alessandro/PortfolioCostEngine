"""Single-use recovery codes for a lost authenticator (SC-11.24). SYNTHETIC accounts only."""

from fastapi.testclient import TestClient
from sqlalchemy import select
from test_mfa import ADMIN, PW, code, person

from pce import auth
from pce.api import app
from pce.db import UserMfaRecovery


def enable_with_codes(name: str) -> tuple[TestClient, dict, str, list[str]]:
    c, csrf = person(name)
    key = c.get("/api/auth/mfa").json()
    r = c.post(
        "/api/auth/mfa",
        json={"secret": key["secret"], "proof": key["proof"], "code": code(key["secret"])},
        headers=csrf,
    )
    body = r.json()
    return c, {"X-CSRF-Token": body["csrf_token"]}, key["secret"], body["recovery_codes"]


def login(name: str, c: str | None) -> int:
    return (
        TestClient(app)
        .post("/api/auth/login", json={"username": name, "password": PW, "code": c})
        .status_code
    )


def test_enabling_shows_ten_codes_once_and_stores_only_keyed_hashes():
    c, _, _, codes = enable_with_codes("rc.ana")
    assert len(codes) == 10 and len(set(codes)) == 10 and all(len(x) == 11 and x[5] == "-" for x in codes)
    with auth.db()() as s:
        stored = s.scalars(
            select(UserMfaRecovery.code_hash).where(UserMfaRecovery.username == "rc.ana")
        ).all()
    assert len(stored) == 10 and not set(codes) & set(stored)
    assert not any(x.replace("-", "") in h for x in codes for h in stored)
    assert c.get("/api/auth/me").json()["recovery_codes_left"] == 10


def test_a_code_signs_in_once_and_is_logged():
    _, _, _, codes = enable_with_codes("rc.ben")
    assert login("rc.ben", codes[0].upper().replace("-", " ")) == 200  # typed loosely still works
    assert login("rc.ben", codes[0]) == 401  # spent
    assert login("rc.ben", "aaaaa-bbbbb") == 401
    assert auth.recovery_codes_left("rc.ben") == 9
    log = TestClient(app).get("/api/audit", headers=ADMIN).json()
    rows = log["events"] if isinstance(log, dict) else log
    used = [e for e in rows if e["action"] == "auth.mfa_recovery_used"]
    assert used and used[0]["detail"]["codes_left"] == 9


def test_new_codes_need_the_authenticator_and_replace_the_old_ones():
    c, csrf, secret, old = enable_with_codes("rc.cara")
    assert c.post("/api/auth/mfa/recovery-codes", json={"code": "000000"}, headers=csrf).status_code == 403
    r = c.post("/api/auth/mfa/recovery-codes", json={"code": code(secret, 1)}, headers=csrf)
    assert r.status_code == 200
    new = r.json()["recovery_codes"]
    assert login("rc.cara", old[1]) == 401 and login("rc.cara", new[1]) == 200


def test_admin_reset_deletes_the_codes():
    enable_with_codes("rc.dan")
    TestClient(app).post("/api/admin/users/rc.dan/reset-password", headers=ADMIN)
    assert auth.recovery_codes_left("rc.dan") == 0
