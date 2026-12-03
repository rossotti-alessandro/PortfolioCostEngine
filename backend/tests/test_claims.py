"""Source tiers, conflict rules and per-figure confidence (SC-7.13, COST_PROTOCOL section 3). SYNTHETIC."""

import os
import tempfile
from decimal import Decimal

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

from conftest import session_headers
from fastapi.testclient import TestClient

from pce.api import app
from pce.finance.claims import Claim, band, resolve, score, score_atoms, tier_of, within_tolerance


def c(source: str, tier: str, value: str, **kw) -> Claim:
    return Claim(source, tier, Decimal(value), **kw)


def test_same_tier_disagreement_goes_to_review_never_averaged():
    r = resolve([c("statement p.2", "T1", "1200.00"), c("debit advice", "T1", "1500.00")])
    assert r.winner is None and r.review and len(r.conflicts) == 1
    # within tolerance (CHF 1 or 2%) is agreement, not a conflict
    r = resolve([c("statement p.2", "T1", "1200.00"), c("debit advice", "T1", "1200.80")])
    assert r.winner is not None and r.winner.value == Decimal("1200.00") and not r.conflicts


def test_observed_beats_contractual_and_contractual_is_kept_as_cross_check():
    contract = c("mandate 0.80%", "T2", "8000.00")
    charged = c("annual cost report", "T1", "8400.00")
    r = resolve([contract, charged])
    assert r.winner is charged and r.cross_checks == [contract]
    assert r.conflicts == [(charged, contract)]  # 5% apart: shown as a difference, never blended


def test_newer_document_wins_within_the_same_tier():
    old = c("KID 2024", "T3", "1.20", kind="rate", as_of="2024-02-01")
    new = c("KID 2025", "T3", "1.08", kind="rate", as_of="2025-02-01")
    r = resolve([old, new])
    assert r.winner is new and r.cross_checks == [old]


def test_name_only_match_capped_at_40():
    s = score("T3", name_only_match=True)
    assert s.score == 40 and s.band == "indicative"
    assert score("T3").score == 80


def test_adjustments_and_bands():
    assert score("T1", corroborated=True).score == 99  # capped
    assert score("T2", conflicted=True).score == 65
    assert score("T6", years_outside_period=1, rate_without_base=True).score == 35
    assert band(35) == "range_only" and band(85) == "strong" and band(None) is None
    assert score("T2", confirmed_by_person=True).verified


def test_tolerances():
    assert within_tolerance("100", "101.9", "rate")  # 2 bps
    assert not within_tolerance("100", "106", "rate")
    assert within_tolerance("100000", "101500")  # 2%
    assert within_tolerance("10.00", "10.90")  # CHF 1


def test_tier_from_measurement_and_documents():
    assert tier_of("observed", {"cost_report"}) == ("T1", None)
    assert tier_of("estimated", {"kid"}) == ("T3", None)
    assert tier_of("estimated", {"emt"}) == ("T3", 85)
    assert tier_of("estimated", {"cost_report"}) == ("T4", None)
    assert tier_of("estimated", set()) == ("T7", None)
    assert tier_of("unknown", set()) is None


def test_score_atoms_rewards_agreement_and_flags_conflict():
    facts = {1: {"document_id": 10, "status": "accepted"}, 2: {"document_id": 11, "status": "extracted"}}
    docs = {10: "cost_report", 11: "cash_statement"}

    def atoms(debit: str) -> list[dict]:
        return [
            {"id": "fee", "measurement": "observed", "amount": "1200.00", "evidence_fact_ids": [1]},
            {
                "id": "debit",
                "measurement": "observed",
                "amount": debit,
                "corroborates": "fee",
                "evidence_fact_ids": [2],
            },
            {"id": "gap", "measurement": "unknown", "amount": None, "evidence_fact_ids": []},
        ]

    ok = score_atoms(atoms("1200.00"), facts, docs)
    assert ok["fee"]["score"] == 99 and ok["fee"]["verified"] and not ok["debit"]["verified"]
    assert "gap" not in ok  # an unknown cost has no figure to score: never a score of 0
    bad = score_atoms(atoms("1500.00"), facts, docs)
    assert bad["fee"]["conflict"] and bad["fee"]["score"] == 75


def test_every_current_figure_on_the_demo_has_a_confidence():
    client = TestClient(app)
    h = session_headers("claims-firm", "claims.senior", "senior")
    pid = client.post("/api/demo/seed", headers=h).json()["id"]
    atoms = client.get(f"/api/prospects/{pid}/analysis", headers=h).json()["current"]["atoms"]
    priced = [a for a in atoms if a["amount"] is not None]
    assert priced and all(a["confidence"]["band"] for a in priced)
    assert all(a["confidence"] is None for a in atoms if a["amount"] is None)
    observed = [a for a in priced if a["measurement"] == "observed"]
    assert observed and all(a["confidence"]["tier"] == "T1" for a in observed)
