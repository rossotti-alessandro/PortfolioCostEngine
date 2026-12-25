"""Firm overview across a firm's reviews (SC-8.32). SYNTHETIC rows and prospects."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers
from fastapi.testclient import TestClient

from pce.api import app
from pce.firm_stats import firm_stats


def row(**summary) -> dict:
    base = {
        "aum": "1000000.00",
        "current_known": "10000.00",
        "current_bps": "100",
        "complete": True,
        "open_requests": 0,
        "saving": None,
        "bound": "point",
        "approved": False,
        "confidence": 60,
        "confidence_band": "indicative",
    }
    return {"summary": {**base, **summary}}


ROWS = [
    row(current_bps="80", saving="2000.00", approved=True, confidence=90, confidence_band="strong"),
    row(current_bps="150", complete=False, open_requests=2, saving="500.50", bound="at_least"),
    # incomplete and nothing known: not determined, must not enter the cost range as 0
    row(
        current_known="0",
        current_bps="0",
        complete=False,
        open_requests=3,
        confidence=None,
        confidence_band=None,
    ),
    row(current_bps="120", saving="-300.00"),  # proposal costs more: not a claimed saving
    {"summary": None},  # created, no documents yet
]


def test_unknown_cost_never_enters_the_range_as_zero():
    c = firm_stats(ROWS)["cost_bps"]
    assert c == {"count": 3, "at_least": 1, "median": "120", "low": "80", "high": "150"}


def test_only_claimed_savings_are_summed():
    s = firm_stats(ROWS)["saving"]
    assert s == {"count": 2, "not_exact": 1, "bound": "at_least", "total": "2500.50"}


def test_opposite_bounds_have_no_common_word():
    up, down = row(saving="10", bound="at_most"), row(saving="20", bound="at_least")
    assert firm_stats([up, down])["saving"]["bound"] is None
    assert firm_stats([up, row(saving="5")])["saving"]["bound"] == "at_most"


def test_review_counts_and_confidence():
    f = firm_stats(ROWS)
    assert f["reviews"] == {
        "total": 5,
        "awaiting_upload": 1,
        "waiting_documents": 2,
        "approved": 1,
        "analysed": 4,
    }
    assert f["confidence"] == {"count": 3, "average": 70, "bands": {"strong": 1, "indicative": 2}}
    assert f["assets"] == "4000000.00"


def test_demo_clients_leave_the_overview_once_a_real_review_is_analysed():
    demo = {**row(aum="9000000.00"), "synthetic": True}
    assert firm_stats([demo, {"summary": None}])["assets"] == "9000000.00"
    f = firm_stats([demo, row()])
    assert f["reviews"]["total"] == 1 and f["assets"] == "1000000.00"


def test_empty_firm_has_no_figures():
    f = firm_stats([])
    assert f["cost_bps"]["median"] is None and f["saving"]["total"] is None and f["assets"] is None


def test_one_firm_never_sees_another_firms_reviews():
    client = TestClient(app)
    a = session_headers("stats-firm-a", "a.senior", "senior")
    b = session_headers("stats-firm-b", "b.senior", "senior")
    assert client.post("/api/demo/seed", headers=a).status_code == 200
    mine = client.get("/api/firm/stats", headers=a).json()
    assert mine["reviews"]["analysed"] >= 1 and mine["cost_bps"]["count"] >= 1
    other = client.get("/api/firm/stats", headers=b).json()
    assert other["reviews"]["total"] == 0 and other["cost_bps"]["median"] is None
