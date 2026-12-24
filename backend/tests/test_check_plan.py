"""The figures a person still has to accept (SC-8.40). SYNTHETIC inputs only."""

from decimal import Decimal

import pytest

from pce.check_plan import check_plan


def ref(fact_id, status="extracted", role="value", engine="pdfplumber-text", confidence=1.0, **review):
    return {
        "fact_id": fact_id,
        "status": status,
        "role": role,
        "engine": engine,
        "confidence": confidence,
        "review": review or None,
    }


def atom(i, amount, *refs, layer="L1", role="counted", **extra):
    return {
        "id": f"a{i}",
        "role": role,
        "layer": layer,
        "label": f"line {i}",
        "amount": amount,
        "evidence": list(refs),
        **extra,
    }


def result(*atoms, holdings=()):
    total = sum((Decimal(a["amount"]) for a in atoms if a["role"] == "counted"), Decimal(0))
    return {"current": {"total_known": str(total), "atoms": list(atoms)}, "holdings": list(holdings)}


def states(plan):
    return {x["key"]: x["reasons"] for x in plan["to_check"]}


@pytest.mark.parametrize("policy", ["light", "balanced", "strict"])
@pytest.mark.parametrize(
    ("doubt", "reason"),
    [
        (ref(1, status="extracted", **{"reasons": []}) | {"review": {"status": "needs_review"}}, "flagged"),
        (ref(1, engine="rapidocr"), "scanned"),
        (ref(1, confidence=0.89), "low_confidence"),
        (ref(1, p_right=0.5), "low_score"),
    ],
)
def test_a_doubt_of_the_reader_is_asked_under_every_policy(policy, doubt, reason):
    plan = check_plan(result(atom(1, "1", doubt), atom(2, "999", ref(2, "accepted"))), {}, policy)
    assert reason in states(plan)["a1"]


def test_the_policy_decides_what_is_asked_beyond_the_doubts():
    r = result(atom(1, "950", ref(1)), atom(2, "50", ref(2)), atom(3, "10", ref(3)))
    assert states(check_plan(r, {}, "light")) == {}
    assert set(states(check_plan(r, {}, "balanced"))) == {"a1"}
    assert set(states(check_plan(r, {}, "strict"))) == {"a1", "a2", "a3"}
    assert set(states(check_plan(r, {}, "light", Decimal(50)))) == {"a1", "a2"}


def test_accepting_every_value_clears_the_line_and_only_open_values_are_offered():
    plan = check_plan(result(atom(1, "100", ref(1, "accepted"), ref(2, engine="rapidocr"))), {})
    assert plan["to_check"][0]["fact_ids"] == [2]
    assert plan["covered_pct"] == 0
    done = check_plan(result(atom(1, "100", ref(1, "accepted"), ref(2, "corrected", engine="rapidocr"))), {})
    assert (done["to_check"], done["confirmed"], done["covered_pct"]) == ([], 1, 100)


def test_areas_add_up_to_the_known_cost_and_count_what_is_not_determined():
    r = result(
        atom(1, "60.50", ref(1)),
        atom(2, "39.50", ref(2), layer="L4"),
        atom(3, None, layer="L2", role="unknown"),
        atom(4, "7", ref(4), layer="L4", role="corroborating"),
        holdings=[
            {"fact_id": 9, "name": "Fund", "value": "1000"},
            {"fact_id": 8, "name": "X", "value": None},
        ],
    )
    plan = check_plan(r, {9: ref(9), 8: ref(8)}, "light")
    areas = {a["key"]: a for a in plan["areas"]}
    assert list(areas) == ["positions", "L1", "L2", "L4"]
    assert sum(Decimal(a["amount"]) for k, a in areas.items() if k != "positions") == Decimal("100.00")
    assert areas["L2"]["not_determined"] == 1 and areas["L2"]["figures"] == 0
    assert areas["positions"]["not_determined"] == 1
    assert plan["figures"] == 4  # the corroborating line needs nobody


def test_a_line_without_a_source_or_with_disagreeing_sources_is_asked():
    r = result(atom(1, "1"), atom(2, "1", ref(2), confidence={"conflict": True}))
    assert states(check_plan(r, {}, "light")) == {"a1": ["no_source"], "a2": ["sources_disagree"]}


def test_no_accuracy_is_shown_until_every_machine_figure_is_measured():
    measured = atom(1, "50", ref(1, p_right=0.98))
    assert check_plan(result(measured, atom(2, "50", ref(2))), {})["accuracy"] is None
    assert (
        check_plan(result(measured, atom(2, "50", ref(2, "accepted"))), {})["accuracy"] == 95
    )  # 99, in steps of 5
    assert check_plan(result(atom(1, "50", ref(1, "accepted"))), {})["accuracy"] is None
    assert (
        check_plan(result(measured, atom(2, "1", ref(2, engine="rapidocr", p_right=0.99))), {})["accuracy"]
        is None
    )
    assert check_plan(result(), {})["accuracy"] is None


def test_the_covered_share_never_rounds_up_to_all():
    r = result(atom(1, "0.4", ref(1, engine="rapidocr")), atom(2, "99.6", ref(2, "accepted")))
    assert check_plan(r, {}, "light")["covered_pct"] == 99


def test_costs_come_before_positions_and_the_largest_first():
    r = result(
        atom(1, "10", ref(1, engine="rapidocr")),
        atom(2, "90", ref(2, engine="rapidocr")),
        holdings=[{"fact_id": 9, "name": "Fund", "value": "5000"}],
    )
    plan = check_plan(r, {9: ref(9, engine="rapidocr")}, "light")
    assert [x["key"] for x in plan["to_check"]] == ["a2", "a1", "position:9"]


def test_a_fee_scaled_to_a_year_says_how_many_days_were_printed() -> None:
    """SC-8.44: the reviewer sees CHF 13'527 and reads 10'117.10 on the page, so say why."""
    atom = {
        "id": "a1", "role": "counted", "layer": "L1", "label": "SYNTHETIC fee", "amount": "13526.53",
        "formula": "observed, annualised × 365/273", "evidence": [],
    }  # fmt: skip
    result = {"current": {"total_known": "13526.53", "atoms": [atom]}, "holdings": []}
    [line] = check_plan(result, {})["to_check"]
    assert line["scaled_days"] == 273
    del atom["formula"]
    assert "scaled_days" not in check_plan(result, {})["to_check"][0]
