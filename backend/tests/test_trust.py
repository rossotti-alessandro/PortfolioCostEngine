"""Per-figure probability in the app (SC-17.24): pinned model, never changes a figure. SYNTHETIC data only."""

from __future__ import annotations

import copy

import pytest

from pce.evaluation import trust as bench
from pce.evaluation.metrics import GoldItem
from pce.extraction import linker, trust
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact, Review


def _fact(
    value: str, field: str, printed: str, snippet: str, y: float = 100, status: str = "accepted"
) -> Fact:
    return Fact(
        key=f"f:{y}:{value}",
        kind="fee_mention",
        field=field,
        label=f"Custody › {snippet}",
        value=value,
        extra={"printed": printed, "label_source": "row", "fee_context": "label"},
        evidence=Evidence(
            page=1,
            bbox=[300, y, 340, y + 10],
            page_width=595,
            page_height=842,
            snippet=snippet,
            region="table",
        ),
        review=Review(status=status),
    )


def _page(number: int, *texts: str) -> PageInfo:
    lines = [Line(number, [Cell(t, (0, 10 * i, 50, 10 * i + 9))], "x") for i, t in enumerate(texts)]
    return PageInfo(number, 595, 842, "pdfplumber-text", lines)


def test_only_the_pinned_model_is_loaded(tmp_path, monkeypatch):
    bad = tmp_path / "trust.pkl"
    bad.write_bytes(b"not the model")
    monkeypatch.setattr(trust, "MODEL", bad)
    monkeypatch.setattr(trust, "_MODEL", None)
    with pytest.raises(linker.ModelRefused):
        trust.apply([_fact("0.25", "rate_pct", "0.25%", "Custody fee 0.25%")])


def test_a_threshold_scores_below_a_fee_and_nothing_else_changes():
    fee = _fact("0.25", "rate_pct", "0.25%", "Custody fee per year 0.25%", y=100)
    bound = _fact("100000", "amount", "CHF 100'000", "up to CHF 100'000", y=130)
    before = [copy.deepcopy(f) for f in (fee, bound)]
    mean = trust.apply([fee, bound])
    assert 0 <= bound.review.p_right < 0.5 < fee.review.p_right <= 1
    assert mean == pytest.approx((fee.review.p_right + bound.review.p_right) / 2, abs=0.001)
    for f, old in zip((fee, bound), before, strict=True):
        assert f.extra.pop("review") == f.review.model_dump()
        f.review.p_right = None
        assert f == old


def test_no_figure_means_not_measured():
    holding = Fact(key="p", kind="position", field="value", label="x", value="5", evidence=Evidence(page=1))
    assert trust.apply([holding]) is None
    assert holding.review is None


def test_a_page_of_rates_without_a_figure_is_named():
    rates = ["0,10 %", "0,20 %", "0,30 %", "0,40 %", "0,50 %"]
    pages = [_page(1, *rates), _page(2, *rates), _page(3, "0,10 %", "text")]
    assert trust.unread_pages(pages, [_fact("0.10", "rate_pct", "0,10 %", "x")]) == [2]


def test_judge_tells_a_fee_from_a_threshold_and_a_wrong_heading():
    gold = [
        GoldItem(file="x", value="0.25%", label="Custody fee per year", page=1, bbox=[300, 100, 340, 110])
    ]
    right = _fact("0.25", "rate_pct", "0.25%", "Custody fee per year 0.25%")
    heading = _fact("0.25", "rate_pct", "0.25%", "0.25%")
    heading.label = "Brokerage"
    other = _fact("100000", "amount", "100'000", "up to 100'000", y=300)
    verdict = lambda f: bench.judge(gold, [f.model_dump(mode="json")])  # noqa: E731
    assert [verdict(f) for f in (right, heading, other)] == [["right"], ["heading"], ["not_a_fee"]]
