"""A parser fact on a cost-grid row keeps the column header the finder found for its value. SYNTHETIC."""

from __future__ import annotations

from test_cost_grid_columns import _grid

from pce.extraction import parsers, verify
from pce.extraction.finder import find_fees
from pce.extraction.models import DocType, DocumentProfile


def test_parser_fact_on_a_grid_row_keeps_the_column_header(monkeypatch) -> None:
    """The cost-report parser reads a row as "label, last amount"; the value's column is in the finder's
    label only, so it joins the parser fact's evidence when the finder's twin is dropped."""
    monkeypatch.setattr(verify, "second_reading", lambda data, facts: None)
    pages = _grid(last_unit="in")  # as OCR reads "in %²": the sign and footnote mark split off
    prof = DocumentProfile(
        doc_type=DocType.COST_REPORT, type_score=3, currency="EUR", institution="Synthetic"
    )
    parsed = parsers.parse_cost_report(pages, prof)
    kept = next(f for f in parsed if f.value == "1.72")
    extra = parsers._cross_check(parsed, find_fees(pages), b"")
    assert all(f.value != "1.72" for f in extra)  # one fact per printed value
    assert "Laufende Kosten" in kept.evidence.snippet and "Laufende Kosten" in kept.extra["finder_label"]
