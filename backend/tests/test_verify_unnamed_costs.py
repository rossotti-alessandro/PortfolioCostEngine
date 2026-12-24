"""On a client's own report a figure that names no cost goes to review (SC-5.64). SYNTHETIC rows."""

from __future__ import annotations

from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact, Review
from pce.extraction.verify import review_unnamed


def _page(*texts: str) -> PageInfo:
    lines = [
        Line(1, [Cell(t, (40, 40 + 14 * i, 300, 50 + 14 * i))], "pdfplumber-text")
        for i, t in enumerate(texts)
    ]
    return PageInfo(1, 595, 842, "pdfplumber-text", lines)


def _status(label: str, page: PageInfo) -> tuple[str, list[str]]:
    fact = Fact(
        key="k",
        kind="fee_mention",
        field="rate_pct",
        value="13.89",
        label=label,
        evidence=Evidence(page=1, engine="pdfplumber-text"),
        review=Review(status="accepted"),
    )
    review_unnamed([fact], [page])
    assert fact.review is not None
    return fact.review.status, fact.review.reasons


REPORT = _page("Musterbericht SYNTHETIC", "Wertentwicklung Ihr Depot", "Depot-Nr. 1")


def test_a_ratio_on_a_client_report_goes_to_review() -> None:
    assert _status("Kennzahlen › Risiko p.a. (in %) | Wert", REPORT) == ("needs_review", ["no_cost_named"])


def test_a_named_cost_or_tax_on_a_client_report_stays_accepted() -> None:
    for label in ("Transaktionskosten", "Advisory fee", "Swiss federal stamp duty", "Margin interest"):
        assert _status(label, REPORT) == ("accepted", [])


def test_a_price_list_names_its_services_without_a_cost_word() -> None:
    prices = _page("Preisverzeichnis SYNTHETIC", "Depotübertragung 15,00 EUR", "Kontoauszug 2,00 EUR")
    assert _status("Depotübertragung", prices) == ("accepted", [])
