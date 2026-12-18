"""Labelling lab (SC-17.20): context pieces per number, strict label check, learned deciders, judge guards.

All pages here are SYNTHETIC, built in code.
"""

from __future__ import annotations

import numpy as np
import pytest

# The learned deciders are a lab tool; scipy is installed in the lab env, not in the app's dependencies.
pytest.importorskip("scipy")

from pce.evaluation.factory.local_vlm import NotLoopback
from pce.evaluation.labelling import judge, learn
from pce.evaluation.labelling import run as R
from pce.evaluation.labelling.context import candidates
from pce.evaluation.metrics import GoldItem
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[list[tuple[str, float, float]]]) -> list[PageInfo]:
    """SYNTHETIC page: each row is a list of (text, x0, x1) cells on one line."""
    lines = []
    for i, row in enumerate(rows):
        y = 100 + 14 * i
        cells = [Cell(t, (x0, y, x1, y + 9)) for t, x0, x1 in row]
        lines.append(Line(1, cells, "pdfplumber-text"))
    return [PageInfo(1, 595, 842, "pdfplumber-text", lines)]


# Two price tables printed side by side; titles are left-aligned, figures right-aligned (SYNTHETIC).
SIDE_BY_SIDE = _page(
    [
        [("Price overview", 51, 168)],
        [
            ("Future FTSE,", 137, 181),
            ("Price in GBP", 221, 270),
            ("Contract value", 390, 462),
            ("Rate", 474, 500),
        ],
        [("Contracts", 137, 199), ("per contract", 221, 262), ("Options", 390, 417), ("per trade", 474, 515)],
        [
            ("up to", 51, 70),
            ("10", 209, 217),
            ("38.00", 283, 302),
            ("up to GBP 20'000", 409, 470),
            ("2.0 %", 528, 544),
        ],
    ]
)


def _by_text(cands, text):
    return next(c for c in cands if c.num.text == text)


def test_band_headers_name_a_figure_under_a_left_aligned_title():
    cands = candidates(SIDE_BY_SIDE)
    price = _by_text(cands, "38.00")
    # no header text overlaps x 283-302, but the band of "Price in GBP" (221 up to 390) holds it
    assert price.ctx["hband"] == "Price in GBP per contract"
    assert price.ctx["hleft"] == "Future FTSE, Contracts"  # the product of the left table
    rate = _by_text(cands, "2.0 %")
    assert rate.ctx["hleft"] == "Contract value Options"  # the product of the right table


def test_every_printed_number_is_a_candidate_and_tied_to_its_gold_figure():
    gold = [
        GoldItem(
            file="s", value="38.00", label="Future FTSE price per contract", page=1, bbox=[283, 142, 302, 151]
        )
    ]
    cands = candidates(SIDE_BY_SIDE, gold)
    assert {c.num.text for c in cands} >= {"10", "38.00", "2.0 %"}
    assert [c.gold for c in cands if c.num.text == "38.00"] == [0]
    assert all(c.gold is None for c in cands if c.num.text != "38.00")


def test_strict_label_check_refuses_a_label_that_is_the_whole_page():
    g = GoldItem(file="s", value="0.25%", label="Custody fee equities", page=1)
    assert R.strict_match(g, {"label": "Custody fee › Equities"})
    page_text = "safekeeping account opening closing transfer delivery statement postage courier coupon"
    long = f"Custody fee equities {page_text}"
    assert not R.strict_match(g, {"label": long})


def test_unit_from_a_percent_header_only_for_a_bare_number():
    page = _page([[("Costs", 51, 90), ("in %", 300, 330)], [("Entry costs", 51, 120), ("0,85", 300, 320)]])
    c = _by_text(candidates(page), "0,85")
    assert R.unit_of(c, "own") == ""
    assert R.unit_of(c, "header") == "%"


def test_linear_decider_learns_a_separable_toy_problem():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(200, 3))
    y = (x[:, 0] > 0).astype(float)
    p = learn.Linear(10.0).fit(x, y).predict(x)
    assert ((p > 0.5) == y).mean() > 0.95


def test_judge_only_talks_to_a_loopback_server():
    with pytest.raises(NotLoopback):
        judge.fee_probability("http://example.com:8091", [{"type": "text", "text": "SYNTHETIC"}])


def test_tagged_text_marks_each_number_once_in_reading_order():
    cands = candidates(SIDE_BY_SIDE)
    lines = [ln.text for ln in SIDE_BY_SIDE[0].lines]
    ids = {i for i, c in enumerate(cands) if c.num.text in ("10", "38.00")}
    text = judge.tagged_text(cands, ids, lines)
    assert text.count("[") == 2 and "]38.00" in text and "]10" in text


def test_hosted_reading_takes_rate_from_percent_header() -> None:
    from pce.evaluation.labelling.hosted import as_rate

    assert as_rate({"label": "1-Year > Fund A > Ongoing (%)", "value": "0.00"})["value"] == "0.00%"
    assert as_rate({"label": "1-Year > Fund A > Ongoing ($)", "value": "0"})["value"] == "0"
    assert as_rate({"label": "Fee (%)", "value": "0.5%"})["value"] == "0.5%"
