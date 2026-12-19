"""Method factory: the hybrid combiners and the run-once record of fresh page sets."""

from pce.evaluation.factory import methods
from pce.extraction.models import Evidence, Fact, Review


def _f(value: str, label: str, bbox=(10, 10, 30, 20), sure: bool = True) -> Fact:
    return Fact(
        key=label,
        kind="fee_rule",
        field="rate_pct",
        label=label,
        value=value,
        evidence=Evidence(page=1, bbox=list(bbox), snippet=label, engine="test"),
        review=Review(status="accepted" if sure else "needs_review"),
    )


A = [_f("0.40", "Custody up to 1 Mio"), _f("0.30", "Custody over 1 Mio", (10, 40, 30, 50))]
B = [_f("0.40", "Depotgebühr", (12, 12, 28, 18)), _f("1.20", "Management fee", (10, 80, 30, 90))]


def test_union_adds_only_new_figures_for_review():
    out, cost = methods.union("a", "b")(None, {"a": A, "b": B})
    assert [f.value for f in out] == ["0.40", "0.30", "1.20"]
    assert out[2].review.status == "needs_review"
    assert cost == ("a", "b")


def test_agree_accepts_only_confirmed_figures():
    out, _ = methods.agree("a", "b")(None, {"a": A, "b": B})
    assert [f.review.status for f in out] == ["accepted", "needs_review"]


def test_vote_needs_two_backers_at_the_same_spot():
    c = [_f("1.20", "Management fee", (11, 81, 29, 89))]
    out, _ = methods.vote("a", "b", "c")(None, {"a": A, "b": B, "c": c})
    assert sorted(f.value for f in out) == ["0.40", "1.20"]


def test_same_number_elsewhere_is_not_agreement():
    far = [_f("0.40", "Brokerage", (300, 500, 320, 510))]
    out, _ = methods.agree("a", "b")(None, {"a": A[:1], "b": far})
    assert out[0].review.status == "needs_review"


def test_gate_uses_strong_method_only_on_hard_pages():
    unsure = [_f("0.40", "x", sure=False), _f("0.50", "y", sure=False)]
    out, cost = methods.gate("cheap", "strong", "extra")(None, {"cheap": unsure, "strong": B})
    assert out[0].label == "Depotgebühr" and cost == ("cheap", "extra")
    out, cost = methods.gate("cheap", "strong", "extra")(None, {"cheap": A, "strong": B})
    assert out[0].label == A[0].label and cost == ("cheap",)


def test_twenty_methods_each_explained():
    assert len(methods.METHODS) == 20
    for m in methods.METHODS.values():
        assert m.how and (m.run or m.combine)
        assert all(p in methods.METHODS for p in m.parts)
