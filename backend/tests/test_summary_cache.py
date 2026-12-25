"""Client list served from kept summaries (SC-11.32): same figures as a fresh calculation after every kind of
change, and no recalculation when nothing changed. SYNTHETIC data only."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import httpx
import pytest
from conftest import session_headers
from fastapi.testclient import TestClient

from pce import api, egress, public_cache, summary_cache

client = TestClient(api.app)
H = session_headers("kept-firm", "kept.senior", "senior")


def listed() -> dict:
    return {r["id"]: r for r in client.get("/api/prospects", headers=H).json()}


def assert_same_as_fresh() -> dict:
    kept = listed()
    summary_cache._KEPT.clear()
    assert kept == listed()
    return kept


@pytest.fixture
def pid(statement_pdf) -> int:
    code = f"KEPT-{len(listed())}"
    body = {"code": code, "label": "SYNTHETIC", "domicile": "CH"}
    pid = client.post("/api/prospects", headers=H, json=body).json()["id"]
    assert listed()[pid]["summary"] is None
    files = [("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))]
    client.post(f"/api/prospects/{pid}/documents", headers=H, files=files)
    return pid


def test_every_change_shows_in_the_list_at_once(pid):
    position = {
        "kind": "position",
        "institution": "SYNTHETIC Bank",
        "label": "Fund",
        "amount": "250000",
        "source": "phone call with the client",
    }
    steps = [
        lambda: client.post(f"/api/prospects/{pid}/manual", json=position, headers=H),
        lambda: client.put(f"/api/prospects/{pid}/proposal", json={"custody_bps": "35"}, headers=H),
        lambda: client.patch(f"/api/prospects/{pid}", json={"domicile": "IT"}, headers=H),
        lambda: client.post(f"/api/prospects/{pid}/approve", json={"note": "SYNTHETIC"}, headers=H),
        lambda: client.put(
            "/api/settings",
            json={**client.get("/api/settings", headers=H).json(), "review_policy": "strict"},
            headers=H,
        ),
    ]
    assert_same_as_fresh()
    for step in steps:
        assert step().status_code < 500
        row = assert_same_as_fresh()[pid]
    assert row["summary"]["aum"] == "250000"
    fid = client.post(f"/api/prospects/{pid}/manual", json=position | {"label": "B"}, headers=H).json()
    listed()
    client.post(f"/api/facts/{fid['fact_id']}/review", json={"action": "reject"}, headers=H)
    assert_same_as_fresh()
    # upload then delete straight away: SQLite reuses the deleted log entry's id
    did = client.get(f"/api/prospects/{pid}/documents", headers=H).json()[0]["id"]
    listed()
    gone = client.delete(f"/api/documents/{did}?reason=uploaded_by_mistake", headers=H)
    assert gone.status_code == 200
    assert_same_as_fresh()


def test_nothing_changed_means_no_recalculation(pid, monkeypatch):
    before = listed()
    monkeypatch.setattr(api, "compute", lambda *_: pytest.fail("recalculated"))
    assert listed() == before
    assert client.get("/api/firm/stats", headers=H).json()["reviews"]["total"] == len(before)
    other = session_headers("kept-other", "kept.other", "senior")
    assert client.get("/api/prospects", headers=other).json() == []


def test_an_unreachable_register_is_asked_once_then_left_alone(monkeypatch):
    calls = []

    def refuse(request):
        calls.append(request.url.host)
        raise httpx.ConnectTimeout("firewall", request=request)

    monkeypatch.setattr(egress, "_unreachable_until", {})
    c = egress.client(transport=httpx.MockTransport(refuse))
    for _ in range(3):
        with pytest.raises(httpx.TransportError):
            c.get("https://data.snb.ch/x")
    assert calls == ["data.snb.ch"]


def test_a_damaged_register_file_is_rebuilt_not_fatal(tmp_path):
    f = tmp_path / "rates.json"
    f.write_text('{"a": 1')
    assert public_cache.load(f) == {}
    public_cache.save(f, {"b": 2})
    public_cache.save(f, {"c": 3})
    assert public_cache.load(f) == {"b": 2, "c": 3}
