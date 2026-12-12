"""Model factory (SC-17.14): statistics, pipeline validity, privacy guard on hosted steps, scoring causes.

All pages here are SYNTHETIC, built in code.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from pce.evaluation.factory import run as R
from pce.evaluation.factory import stats
from pce.evaluation.factory.corpus import Unit, gold_items
from pce.evaluation.factory.score import score_unit
from pce.evaluation.factory.steps import Pipeline, locate_finder, locate_line, valid
from pce.extraction.layout import Cell, Line, PageInfo


def _page(rows: list[list[tuple[str, float]]]) -> list[PageInfo]:
    """SYNTHETIC page: each row is a list of (text, x0) cells on one line."""
    lines = []
    for i, row in enumerate(rows):
        y = 100 + 20 * i
        cells = [Cell(t, (x, y, x + 6 * len(t), y + 9)) for t, x in row]
        lines.append(Line(1, cells, "pdfplumber-text"))
    return [PageInfo(1, 595, 842, "pdfplumber-text", lines)]


def _unit(condition: str = "digital", page_id: str = "synthetic-client-statement") -> Unit:
    return Unit(page_id, "synthetic.pdf", "custody_tariff", "en", condition, Path("/nonexistent.pdf"))


# ---------- statistics ----------


def test_wilson_matches_textbook_and_handles_extremes():
    lo, hi = stats.wilson(8, 10)
    assert round(lo, 3) == 0.490 and round(hi, 3) == 0.943
    lo0, hi0 = stats.wilson(0, 20)
    assert lo0 == 0.0 and 0.15 < hi0 < 0.17  # "0 errors in 20" still allows ~16%
    assert stats.wilson(0, 0) is None


def test_mcnemar_exact_values():
    assert stats.mcnemar_exact(0, 0) == 1.0
    assert stats.mcnemar_exact(5, 5) == 1.0
    assert round(stats.mcnemar_exact(10, 0), 4) == round(2 / 2**10, 4)
    assert stats.mcnemar_exact(9, 1) < 0.05 < stats.mcnemar_exact(7, 3)


def test_holm_is_monotone_and_never_below_raw():
    raw = [0.01, 0.04, 0.03, 0.5]
    adj = stats.holm(raw)
    assert adj == [0.04, 0.09, 0.09, 0.5]
    assert all(a >= r for a, r in zip(adj, raw, strict=True))


def test_bootstrap_is_deterministic_and_brackets_the_estimate():
    clusters = [(9, 10), (5, 10), (10, 10), (7, 10)]
    a = stats.cluster_bootstrap(clusters)
    assert a == stats.cluster_bootstrap(clusters)
    assert a[0] <= 31 / 40 <= a[1]
    d, lo, hi = stats.paired_bootstrap([(5, 9, 10), (6, 8, 10), (7, 9, 10)])
    assert d == pytest.approx(8 / 30) and lo <= d <= hi and lo > 0


# ---------- which pipelines may run ----------


def test_hosted_steps_refuse_client_and_degraded_pages():
    hosted = Pipeline("text", "hosted", "none")
    reviewed = Pipeline("text", "finder", "none", "hosted-agree")
    # a page with no stored public answer (any client document) can never reach a hosted step
    assert valid(hosted, _unit()) is not None
    assert valid(reviewed, _unit()) is not None
    assert valid(hosted, _unit("photo", "kid-21shares-ch0454664001-en-p3")) is not None


def test_invalid_combinations_are_named_not_scored():
    assert valid(Pipeline("text", "finder", "none"), _unit("scan")) == "no text layer on an image copy"
    assert valid(Pipeline("rapidocr", "finder", "second:rapidocr"), _unit()) is not None
    assert valid(Pipeline("text", "production", "builtin"), _unit()) is not None
    assert valid(Pipeline("auto", "production", "none"), _unit()) is not None
    assert valid(R.REFERENCE, _unit("photo")) is None
    assert valid(Pipeline("tesseract", "finder", "second:rapidocr"), _unit("scan")) is None


def test_grid_has_one_app_reference_and_no_duplicates():
    g = R.grid()
    assert len(g) == len(set(g))
    assert sum(p == R.REFERENCE for p in g) == 1
    assert all(p.checker != "builtin" for p in g if p.locator != "production")


# ---------- locators never invent numbers ----------

ROWS = [
    [("Custody fee", 40), ("0.25 %", 300)],
    [("Brokerage commission", 40), ("CHF 45.00", 300)],
    [("Account number", 40), ("12345", 300)],
]


@pytest.mark.parametrize("locate", [locate_line, locate_finder])
def test_locators_only_return_printed_values(locate):
    pages = _page(ROWS)
    facts = locate(_unit(), pages)
    printed = {Decimal("0.25"), Decimal("45.00")}
    assert facts and all(Decimal(f.value) in printed for f in facts)


# ---------- scoring and where figures are lost ----------


def test_score_unit_attributes_every_gold_figure_to_one_cause():
    pages = _page([*ROWS, [("Safekeeping minimum", 40), ("CHF 80.00", 300)]])
    gold = gold_items(
        "synthetic",
        [
            {"label": "Custody fee", "value": "0.25%"},
            {"label": "Brokerage commission", "value": "CHF 45.00"},
            {"label": "Exit fee", "value": "1.00%"},  # not printed anywhere: not read
            {"label": "Safekeeping minimum", "value": "CHF 80.00"},  # printed, dropped below
        ],
        "digital",
    )
    facts = [f for f in locate_finder(_unit(), pages) if f.value != "80.00"]
    for f in facts:
        f.review = None
    s = score_unit(gold, facts, pages)
    assert s["correct"] == 2 and s["cause_not_read"] == 1 and s["cause_read_not_located"] == 1
    assert sum(
        s[f"cause_{c}"]
        for c in ("correct", "not_read", "read_not_located", "located_mislabelled", "wrong_value")
    ) == len(gold)
    assert s["hits"] == "1100" and s["missing_as_zero"] == 0


def test_a_zero_where_a_figure_is_printed_counts_as_missing_as_zero():
    pages = _page([[("Custody fee", 40), ("0.00 %", 300)]])
    gold = gold_items("synthetic", [{"label": "Custody fee", "value": "0.25%"}], "digital")
    s = score_unit(gold, locate_finder(_unit(), pages), pages)
    assert s["wrong_value"] == 1 and s["missing_as_zero"] == 1


def test_paired_counts_discordant_figures():
    ref = [{"unit": "a", "doc": "d1", "hits": "1100"}, {"unit": "b", "doc": "d2", "hits": "10"}]
    cand = [{"unit": "a", "doc": "d1", "hits": "1110"}, {"unit": "b", "doc": "d2", "hits": "11"}]
    p = R.paired(ref, cand)
    assert (p["only_candidate"], p["only_reference"]) == (2, 0)
    assert p["diff"] == pytest.approx(2 / 6)


def test_wrong_value_at_the_gold_spot_is_a_misread_elsewhere_is_not():
    pages = _page([[("Custody fee", 40), ("0.35 %", 300)], [("Custody fee minimum", 40), ("0.50 %", 300)]])
    facts = locate_finder(_unit(), pages)
    at_spot = next(f for f in facts if f.value == "0.35")
    gold = gold_items(
        "synthetic", [{"label": "Custody fee", "value": "0.25%", "bbox": at_spot.evidence.bbox}], "digital"
    )
    s = score_unit(gold, [at_spot], pages)
    assert s["wrong_value"] == 1 and s["misread"] == 1
    gold[0].bbox = [0, 0, 1, 1]  # the gold figure printed elsewhere: a look-alike row, not a misread
    s = score_unit(gold, [at_spot], pages)
    assert s["wrong_value"] == 1 and s["misread"] == 0


def test_best_pairing_does_not_depend_on_order_greedy_does():
    """Two "Minimum" rows: greedy gives the first gold figure the fact the second one needed."""
    pages = _page(
        [[("Minimum fee bonds", 40), ("CHF 50.00", 300)], [("Minimum fee", 40), ("CHF 40.00", 300)]]
    )
    facts = locate_finder(_unit(), pages)
    gold = gold_items(
        "synthetic",
        [
            {"label": "Minimum fee", "value": "CHF 50.00"},
            {"label": "Minimum fee", "value": "CHF 40.00"},
        ],
        "digital",
    )
    for f in facts:
        f.review = None
    s = score_unit(gold, list(reversed(facts)), pages)
    assert s["correct"] == 2
    assert s["greedy_correct"] <= s["correct"]
