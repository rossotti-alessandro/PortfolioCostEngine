"""Router (SC-21.3): a second model only where the read looks weak; every escalation names why."""

from types import SimpleNamespace

from pce.ai import router
from pce.evaluation.factory import steps
from pce.evaluation.factory.corpus import Unit
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact, Review


def page(
    engine: str = "pdfplumber-text", confidence: float = 1.0, text: str = "Custody fee 0.25%"
) -> PageInfo:
    line = Line(1, [Cell(text, (72.0, 100.0, 300.0, 112.0))], engine, confidence)
    return PageInfo(1, 595, 842, engine, [line])


def fee(value: str = "0.25", status: str = "accepted") -> Fact:
    return Fact(
        key=f"fee:{value}:{status}",
        kind="fee_observed",
        field="rate_pct",
        label="Custody fee",
        value=value,
        evidence=Evidence(page=1, bbox=[72, 100, 300, 112]),
        review=Review(status=status),
    )


def test_clean_digital_read_gets_no_reviewer():
    r = router.route([page()], [fee()], "kid", reviewer="openai:qwen@http://127.0.0.1:8091/v1")
    assert r.level == "easy" and r.reviewer is None and r.reasons == []
    assert (r.reader, r.checker) == ("app", "rules") and r.explanation == "clean digital read"


def test_each_signal_is_named():
    assert router.route([page("rapidocr", 0.97)], [fee()]).reasons == ["scanned"]
    assert router.route([page("rapidocr", 0.6)], [fee()]).reasons == ["scanned", "low_ocr_confidence"]
    doubtful = [fee(str(i), "needs_review" if i < 2 else "accepted") for i in range(6)]
    assert router.route([page()], doubtful).reasons == ["many_doubts"]
    assert router.route([page()], [fee(str(i), "needs_review") for i in range(3)]).level == "easy"  # too few
    assert router.route([page()], []).reasons == ["nothing_read"]
    assert router.route([page()], [fee()], "unknown").reasons == ["unknown_type"]
    assert router.route([page()], [fee()], "cost_report").reasons == ["weak_type"]
    assert router.route([page()], [fee()], "kid").level == "easy"
    assert router.route([PageInfo(1, 595, 842, "pdfplumber-text", [])], [fee()]).reasons == ["scanned"]


def test_hard_document_gets_the_configured_reviewer_and_an_explanation():
    r = router.route([page("tesseract-ocr", 0.5)], [], reviewer="api:claude-fable-5-2")
    assert r.level == "hard" and r.reviewer == "api:claude-fable-5-2"
    assert "OCR" in r.explanation and "no fee value" in r.explanation


def test_factory_routed_reviewer_only_reviews_hard_units(monkeypatch, tmp_path):
    pdf = tmp_path / "p.pdf"
    pdf.write_bytes(b"%PDF SYNTHETIC")
    unit = Unit("g-x-p1", "x.pdf", "tariff_ch", "en", "digital", pdf)
    monkeypatch.setattr(steps, "REVIEWERS", (*steps.REVIEWERS, "routed:api:m", "api:m-agree"))
    monkeypatch.setattr(steps, "_model_answers", lambda source, u: [])  # the model confirms nothing
    monkeypatch.setattr(
        steps, "classify", lambda pages: SimpleNamespace(doc_type=SimpleNamespace(value="kid"))
    )
    easy = steps.review("routed:api:m", unit, [fee()], [page()])
    assert easy[0].review.status == "accepted"  # easy: the app's value stands
    hard = steps.review("routed:api:m", unit, [fee()], [page("rapidocr", 0.5)])
    assert hard[0].review.status == "needs_review"  # hard: the unconfirmed value goes to a person
