"""Client scorecard (SC-7.25): missing never raises the score, no unclaimed saving, every figure traced."""

from __future__ import annotations

import copy
import json
from decimal import Decimal

from pce.scorecard import band, scorecard

SYNTHETIC = {
    "coverage": [
        {
            "institution": "Bank Alpha (Synthetic)",
            "cells": {"L1": "observed", "L2": "estimated", "L5": "not_applicable"},
        },
        {"institution": "Bank Beta (Synthetic)", "cells": {"L1": "unknown", "L4": "partial"}},
    ],
    "current": {
        "total_known": "10000.00",
        "total_bps": "100.0",
        "is_complete": False,
        "unknown": ["cur:Bank Beta (Synthetic):SERVICE:unknown"],
        "by_measurement": {"observed": "6000.00", "contractual": "1500.00", "estimated": "2500.00"},
    },
    "review": {"facts": 12, "reviewed": 3, "rejected": 2},
    "holdings": [{"value": "600000.00"}, {"value": "400000.00"}, {"value": None}, {"value": "0"}],
    "hidden_range": {"low": "0", "high": "0", "estimated": 0, "not_estimated": 2},
    "scenarios": {
        "current_comparable": {"total_bps": "98.0"},
        "same_holdings": {
            "ledger": {"total_bps": "80.0"},
            "comparison": {
                "annual_saving": "1800.00",
                "annual_saving_bps": "18.0",
                "bound": "at_least",
                "migration_one_off": "500.00",
                "first_year_net": "1300.00",
                "payback_months": "3.3",
                "caveats": [
                    "Some current costs are not determined; the true saving is likely higher than shown."
                ],
                "saving_claimed": True,
            },
        },
    },
    "requests": [
        {"key": "r2", "title": "Second", "priority": 2, "status": "open"},
        {"key": "r1", "title": "First", "priority": 1, "status": "open"},
        {"key": "r0", "title": "Received", "priority": 0, "status": "received"},
    ],
    "review_points": [
        {"key": "p1", "kind": "not_determined", "severity": "high", "vars": {"label": "Beta custody"}},
        {"key": "p2", "kind": "unreviewed", "severity": "low", "vars": {}},
    ],
    "internal": {"margin": "SECRET-MARGIN-123"},
}


def components(sc: dict) -> dict:
    return {c["key"]: c for c in sc["confidence"]["components"]}


def test_components_and_average():
    sc = scorecard(copy.deepcopy(SYNTHETIC))
    c = components(sc)
    assert c["coverage"]["score"] == 63  # (2 filled + 0.5 partial) / 4 expected; not_applicable not expected
    assert c["evidence"]["score"] == 75  # observed + contractual over known
    assert c["checked"]["score"] == 30  # 3 of 10 live facts (rejected ones do not count)
    assert c["valued"]["score"] == 75  # a value of 0 is a value; None is not
    assert sc["confidence"]["score"] == 61 and sc["confidence"]["band"] == "indicative"


def test_unknown_cost_lowers_coverage_and_cost_is_at_least():
    worse = copy.deepcopy(SYNTHETIC)
    worse["coverage"][0]["cells"]["L3"] = "unknown"
    assert (
        components(scorecard(worse))["coverage"]["score"]
        < components(scorecard(SYNTHETIC))["coverage"]["score"]
    )
    cost = scorecard(SYNTHETIC)["cost"]
    assert cost["bound"] == "at_least" and cost["unknown_items"] == 1
    assert cost["total_known"] == "10000.00" and cost["proposal_bps"] == "80.0"  # copied, not recomputed


def test_no_saving_when_engine_does_not_claim_one():
    a = copy.deepcopy(SYNTHETIC)
    cmp = a["scenarios"]["same_holdings"]["comparison"]
    cmp.update(saving_claimed=False, caveats=["No saving is claimed: no current cost is known."])
    s = scorecard(a)["saving"]
    assert s == {
        "claimed": False,
        "reasons": cmp["caveats"],
        "inputs": ["scenarios.same_holdings.comparison"],
    }


def test_every_input_resolves_in_the_payload():
    sc = scorecard(SYNTHETIC)
    paths = [p for c in sc["confidence"]["components"] for p in c["inputs"]]
    paths += sc["cost"]["inputs"] + sc["saving"]["inputs"]
    for path in paths:
        node: object = SYNTHETIC
        for part in path.split("."):
            part = part.removesuffix("[]")
            node = node[0] if isinstance(node, list) else node
            assert isinstance(node, dict) and part in node, path
            node = node[part]


def test_never_emits_internal_economics():
    assert "SECRET-MARGIN" not in json.dumps(scorecard(SYNTHETIC))


def test_actions_open_requests_first_then_high_review_points():
    sc = scorecard(SYNTHETIC)
    assert [x["key"] for x in sc["actions"]] == ["r1", "r2", "p1"] and sc["actions_total"] == 3


def test_empty_prospect_has_no_score_not_zero():
    empty = copy.deepcopy(SYNTHETIC)
    empty.update(coverage=[], holdings=[], review={"facts": 0, "reviewed": 0, "rejected": 0})
    empty["current"].update(total_known="0.00", by_measurement={})
    assert scorecard(empty)["confidence"] == {
        "score": None,
        "band": None,
        "components": scorecard(empty)["confidence"]["components"],
    }
    assert band(None) is None and band(85) == "strong" and band(84) == "supported" and band(39) == "weak"


def complete(a: dict) -> dict:
    """SYNTHETIC with every cost known, every position valued, no open request and no review point."""
    a = copy.deepcopy(a)
    a["current"].update(is_complete=True, unknown=[])
    a["holdings"] = [{"value": "600000.00"}, {"value": "400000.00"}]
    a["requests"] = []
    a["review_points"] = []
    return a


def test_verdict_incomplete_counts_each_reason():
    v = scorecard(SYNTHETIC)["verdict"]
    assert v["status"] == "incomplete"
    reasons = {r["code"]: r["n"] for r in v["reasons"]}
    assert reasons["unknown_costs"] == 1
    assert reasons["unvalued_positions"] == 1  # None has no value; "0" is a value
    assert reasons["open_requests"] == 2  # the received one does not count
    assert "review_points" not in reasons  # p1 is a not-determined cost, already counted above
    empty = complete(SYNTHETIC)
    empty["holdings"] = []
    assert {r["code"] for r in scorecard(empty)["verdict"]["reasons"]} == {"no_positions"}


def test_verdict_check_when_a_high_or_medium_point_is_open():
    a = complete(SYNTHETIC)
    a["review_points"] = [
        {"key": "x", "kind": "extraction_flag", "severity": "high", "vars": {}},
        {"key": "y", "kind": "unused_mentions", "severity": "medium", "vars": {}},
        {"key": "z", "kind": "large_driver", "severity": "low", "vars": {}},
    ]
    v = scorecard(a)["verdict"]
    assert v["status"] == "check" and v["reasons"] == [{"code": "review_points", "n": 2}]


def test_verdict_ready_with_only_low_points():
    a = complete(SYNTHETIC)
    a["review_points"] = [{"key": "z", "kind": "large_driver", "severity": "low", "vars": {}}]
    assert scorecard(a)["verdict"] == {"status": "ready", "reasons": []}


def test_verdict_ignores_internal_economics():
    a = copy.deepcopy(SYNTHETIC)
    del a["internal"]
    assert scorecard(a)["verdict"] == scorecard(SYNTHETIC)["verdict"]


def with_lines(a: dict) -> dict:
    """complete() plus two counted lines: CHF 8,000 unchecked, CHF 2,000 confirmed by a person."""
    a = complete(a)
    a["current"]["atoms"] = [
        {"role": "counted", "amount": "8000.00", "evidence": [{"fact_id": 1, "status": "extracted"}]},
        {"role": "counted", "amount": "2000.00", "evidence": [{"fact_id": 2, "status": "accepted"}]},
        {"role": "unknown", "amount": None, "evidence": []},
    ]
    return a


def test_policy_strict_needs_every_counted_line_confirmed():
    a = with_lines(SYNTHETIC)
    assert scorecard(a)["verdict"]["status"] == "ready"  # balanced: unchecked alone does not block
    v = scorecard(a, "strict")["verdict"]
    assert v == {"status": "check", "reasons": [{"code": "unchecked_figures", "n": 1}]}


def test_policy_light_ignores_medium_points():
    a = complete(SYNTHETIC)
    a["review_points"] = [{"key": "y", "kind": "unused_mentions", "severity": "medium", "vars": {}}]
    assert scorecard(a)["verdict"]["status"] == "check"
    assert scorecard(a, "light")["verdict"]["status"] == "ready"


def test_amount_threshold_flags_unconfirmed_lines_at_or_above_it():
    a = with_lines(SYNTHETIC)
    v = scorecard(a, "balanced", Decimal("8000"))["verdict"]
    assert v == {"status": "check", "reasons": [{"code": "above_amount", "n": 1}]}
    assert scorecard(a, "balanced", Decimal("8000.01"))["verdict"]["status"] == "ready"
    assert scorecard(a, "light", Decimal("1000"))["verdict"]["reasons"] == [{"code": "above_amount", "n": 1}]
