"""SC-17.1: the evaluation scorecard's confidence bounds and verdicts (SYNTHETIC counts)."""

from __future__ import annotations

import pytest

from pce.evaluation.scorecard import items_to_prove, judge, lower_bound, upper_bound


def test_zero_errors_bound_follows_the_rule_of_three() -> None:
    assert upper_bound(0, 300) == pytest.approx(3 / 300, rel=0.01)
    assert upper_bound(0, 89) == pytest.approx(0.033, abs=0.001)
    assert items_to_prove(0.01) == 299


def test_bounds_match_clopper_pearson_reference_values() -> None:
    # Reference: scipy.stats.beta.ppf(0.95, k + 1, n - k) for the one-sided upper bound
    assert upper_bound(5, 100) == pytest.approx(0.1024, abs=0.0005)
    assert lower_bound(95, 100) == pytest.approx(1 - 0.1024, abs=0.0005)
    assert upper_bound(10, 10) == 1.0


def _row(**kw: object) -> dict:
    return {"kind": "min_rate", "target": 0.98, **kw}


def test_verdicts_are_non_compensatory_and_honest_about_small_gold_sets() -> None:
    assert judge(_row(k=89, n=89))["verdict"] == "pass, not proven"  # 100% but the bound is 96.7%
    assert judge(_row(k=995, n=1000))["verdict"] == "pass"
    assert judge(_row(k=80, n=100))["verdict"] == "FAIL"
    assert judge(_row(k=80, n=100, gate=False))["verdict"] == "tracked"
    assert judge(_row(k=None, n=None))["verdict"] == "not run"
    wrong = {"kind": "max_errors", "target": 0.01}
    assert judge({**wrong, "k": 0, "n": 89})["verdict"] == "pass, not proven"
    assert judge({**wrong, "k": 0, "n": 400})["verdict"] == "pass"
    assert judge({**wrong, "k": 15, "n": 49})["verdict"] == "FAIL"


def test_a_rate_without_counts_has_no_bound() -> None:
    row = judge(_row(rate=0.713, gate=False))
    assert row["value"] == 0.713 and row["bound"] is None and row["verdict"] == "tracked"
