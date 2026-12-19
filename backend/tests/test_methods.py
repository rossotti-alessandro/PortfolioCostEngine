"""Method factory: the hybrid combiners and the run-once record of fresh page sets."""

from pce.evaluation.factory import fusion, methods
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


def test_confirmed_union_adds_extras_only_with_a_judge():
    judge = [_f("1.20", "Mgmt", (11, 81, 29, 89))]
    out, _ = methods.confirmed_union("a", "b", "c")(None, {"a": A, "b": B, "c": judge})
    assert [f.value for f in out] == ["0.40", "0.30", "1.20"] and out[2].review.status == "needs_review"
    out, _ = methods.confirmed_union("a", "b", "c")(None, {"a": A, "b": B, "c": []})
    assert len(out) == 2


def test_medoid_vote_keeps_the_label_most_like_the_others():
    def u(label):
        return [_f("0.40", label, (12, 12, 28, 18))]

    got = {"app": u("Custody fee p.a."), "linker": u("Custody fee"), "grid": u("Total")}
    out, _ = fusion.medoid_vote(None, got)
    assert len(out) == 1 and out[0].label == "Custody fee p.a."
    assert out[0].review.status == "accepted"  # three readers, all sure
    out, _ = fusion.medoid_vote(None, {"app": u("Custody fee")})
    assert out == []  # one reader alone is no vote


def test_family_names_of_every_page_set_map_to_one_list():
    assert fusion.family("tariff_eu") == fusion.family("custody_tariff") == "tariff"
    assert fusion.family("cost_disclosure") == "costs" and fusion.family("kid_priips") == "kid"
    assert fusion.family("something") == "other"


def test_every_method_explained():
    assert len(methods.METHODS) == 32
    for m in methods.METHODS.values():
        assert m.how and (m.run or m.combine)
        assert all(p in methods.METHODS for p in (*m.parts, *m.adds))


def test_bench_grid_reuses_named_methods_and_ranks_by_mean():
    from pce.evaluation.factory import bench

    names = bench.grid_methods({"reader": ["text", "tesseract"], "context": ["none", "table"]})
    assert names[:2] == ["app", "app-table"] and "app[tesseract,table]" in methods.METHODS
    row = {"found": 0.9, "sure_wrong": 1, "secs": 2.0}
    sets = {"a": {"x": row, "y": {**row, "found": 0.5}}, "b": {"y": {**row, "found": 0.7}}}
    board = bench.leaderboard(sets)
    assert board.index("| 1 | x |") < board.index("| 2 | y |")
