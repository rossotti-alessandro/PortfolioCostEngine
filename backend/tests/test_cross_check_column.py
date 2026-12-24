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


def test_parser_fact_keeps_the_section_the_finder_found() -> None:
    """A cost report repeats "Ongoing" under service costs and under product costs. The parser's fact reads
    the row alone; the finder's section for the same value joins its evidence, the parser's label stays."""
    kept = find_fees(_grid())[0].model_copy(deep=True)
    kept.label, kept.evidence.snippet = "Ongoing", "Ongoing 8,251.37"
    found = kept.model_copy(deep=True)
    found.extra["heading"] = "SYNTHETIC Aggregated costs › Product costs"
    parsers._column_context(kept, found)
    assert kept.label == "Ongoing"
    assert kept.evidence.snippet == "Ongoing 8,251.37 · SYNTHETIC Aggregated costs › Product costs"
    parsers._column_context(kept, found)  # said once
    assert kept.evidence.snippet.count("Product costs") == 1


def test_agreeing_parser_twin_shows_the_finder_label_as_context(monkeypatch) -> None:
    """A parser fee fact the finder confirms keeps its own label; the finder's section, row and column
    join its evidence. A parser fact the finder reads differently gets no such context."""
    monkeypatch.setattr(verify, "second_reading", lambda data, facts: None)
    found = [f for f in find_fees(_grid()) if f.value in ("97.80", "403.00")]
    agree, differ = (f.model_copy(deep=True) for f in found)
    for twin in (agree, differ):
        twin.kind, twin.label, twin.evidence.snippet = "fee_observed", "Row", "Row"
    differ.value = "404.00"
    parsers._cross_check([agree, differ], found, b"")
    assert agree.label == "Row" and agree.evidence.snippet.startswith("Row · ")
    for part in ("SYNTHETIC Kostenübersicht", "Dienstleistungskosten", "Einmalige Kosten in EUR"):
        assert agree.evidence.snippet.count(part) == 1  # every part of the finder's label, said once
    assert differ.evidence.snippet == "Row"
