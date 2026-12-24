"""Learned header linker in the app (SC-5.50): pinned model, extras only for review. SYNTHETIC data only."""

from __future__ import annotations

import io

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from pce.extraction import linker, parsers, tablemodel
from pce.extraction.layout import PageInfo
from pce.extraction.models import Evidence, Fact


def _pdf() -> bytes:
    """SYNTHETIC price list: one grid with a two-word column header and a row label per figure."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, 780, "SYNTHETIC Bank price list")
    c.setFont("Helvetica", 9)
    c.drawString(250, 750, "Online orders")
    c.drawString(400, 750, "Phone orders")
    for i, (row, a, b) in enumerate([("Swiss shares", "0.30 %", "0.45 %"), ("Bonds", "0.20 %", "0.35 %")]):
        y = 735 - 15 * i
        c.drawString(50, y, row)
        c.drawString(250, y, a)
        c.drawString(400, y, b)
    c.drawString(50, 690, "Custody fee per year 0.25 %")
    c.save()
    return buf.getvalue()


def test_a_model_file_that_is_not_the_pinned_one_is_refused(tmp_path):
    bad = tmp_path / "linker.pkl"
    bad.write_bytes(b"not the model")
    with pytest.raises(linker.ModelRefused):
        linker.load(bad, linker.MODEL_SHA256)
    with pytest.raises(linker.ModelRefused):
        linker.load(tmp_path / "missing.pkl", linker.MODEL_SHA256)


def test_the_shipped_model_names_grid_figures():
    items = linker.run_page(_pdf(), 1)
    labels = {it["value"]: it["label"] for it in items}
    assert "Swiss shares" in labels["0.45"] and "Phone" in labels["0.45"]


def _fact(value: str, bbox: list[float]) -> Fact:
    return Fact(
        key=f"f:{value}",
        kind="fee_mention",
        field="rate_pct",
        label="x",
        value=value,
        evidence=Evidence(
            page=1, bbox=bbox, page_width=595, page_height=842, snippet="", engine="pdfplumber-text"
        ),
    )


def test_extras_are_new_figures_in_a_table_the_app_read_and_always_need_review(monkeypatch):
    """Kept: a figure in the row of a fact the app read. Skipped: the app's own figure again, a figure in
    no row or column the app read, a page read by OCR."""
    items = [
        {"value": "0.45", "rate": True, "label": "Swiss shares Phone orders", "bbox": [400, 100, 420, 109]},
        {"value": "0.30", "rate": True, "label": "Swiss shares Online orders", "bbox": [250, 100, 270, 109]},
        {"value": "2021", "rate": False, "label": "Year", "bbox": [500, 500, 520, 509]},
    ]
    monkeypatch.setattr(linker, "run_page", lambda _data, _page: [dict(i) for i in items])
    known = [_fact("0.30", [250, 100, 270, 109])]
    pages = [PageInfo(1, 595, 842, "pdfplumber-text"), PageInfo(2, 595, 842, "rapidocr")]
    got = linker.extras(b"", pages, known)
    assert [(f.value, f.label) for f in got] == [("0.45", "Swiss shares Phone orders")]
    assert got[0].review.status == "needs_review" and got[0].review.reasons == ["linker_only"]
    assert got[0].field == "rate_pct" and got[0].extra["label_source"] == "linker"


def test_a_figure_the_app_read_gets_the_linker_header_words_it_lacks(monkeypatch):
    items = [
        {"value": "0.30", "rate": True, "label": "Swiss shares Online orders", "bbox": [250, 100, 270, 109]}
    ]
    monkeypatch.setattr(linker, "run_page", lambda _data, _page: [dict(i) for i in items])
    known = [_fact("0.30", [250, 100, 270, 109])]
    known[0].label = "Swiss shares"
    assert linker.extras(b"", [PageInfo(1, 595, 842, "pdfplumber-text")], known) == []
    assert known[0].label == "Swiss shares | Swiss shares Online orders"
    assert known[0].extra["label_rule"] == "Swiss shares" and known[0].value == "0.30"


def test_a_row_the_price_list_parser_read_is_not_offered_again(monkeypatch):
    """The parser's evidence is the whole row, so the figure's box lies inside it."""
    items = [
        {"value": "80.00", "rate": False, "label": "Brokerage on trades", "bbox": [502, 285, 545, 294]},
        {"value": "90.00", "rate": False, "label": "Brokerage on trades", "bbox": [402, 285, 445, 294]},
    ]
    monkeypatch.setattr(linker, "run_page", lambda _data, _page: [dict(i) for i in items])
    known = [_fact("80.00", [50, 285, 545, 294])]
    known[0].kind, known[0].label = "fee_rule", "Minimum per trade"
    got = linker.extras(b"", [PageInfo(1, 595, 842, "pdfplumber-text")], known)
    assert [f.value for f in got] == ["90.00"]
    assert known[0].label == "Minimum per trade"
    items[0]["label"] = "Transactions Minimum per trade"
    linker.extras(b"", [PageInfo(1, 595, 842, "pdfplumber-text")], known)
    assert known[0].label == "Transactions › Minimum per trade"


def test_with_the_linker_off_extract_is_unchanged_and_on_it_only_adds_review_items(monkeypatch):
    monkeypatch.setenv("PCE_LINKER", "off")
    off, _ = parsers.extract("synthetic.pdf", _pdf())
    monkeypatch.setenv("PCE_LINKER", "on")
    on, _ = parsers.extract("synthetic.pdf", _pdf())
    before = {f.key: f for f in off.facts}
    assert all(f.key in {g.key for g in on.facts} for f in off.facts)
    for f in on.facts:
        if f.key not in before:
            assert f.review.status == "needs_review"


def test_table_model_auto_stays_off_without_weights(monkeypatch, tmp_path):
    monkeypatch.delenv("PCE_TABLE_MODEL", raising=False)
    monkeypatch.delenv("PCE_TABLE_MODEL_DIR", raising=False)
    assert tablemodel.mode() == "off"
    monkeypatch.setenv("PCE_TABLE_MODEL_DIR", str(tmp_path / "missing"))
    assert tablemodel.mode() == "off"
    monkeypatch.setenv("PCE_TABLE_MODEL", "on")
    assert tablemodel.mode() == "on"
