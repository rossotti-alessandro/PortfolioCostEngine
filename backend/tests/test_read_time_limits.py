"""Time limits for reading one OCR page and one document (SC-11.21)."""

import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pypdfium2
import pytest
from conftest import FEE_LINE, session_headers, write_text_pdf
from fastapi.testclient import TestClient

from pce import api
from pce.extraction import documents, layout


def test_tesseract_page_timeout_leaves_the_page_empty(tmp_path, monkeypatch):
    import pytesseract

    pdf = tmp_path / "scan.pdf"
    write_text_pdf(pdf, [(72, 700, 12, FEE_LINE)])
    seen: dict = {}

    def slow(*args, **kwargs):
        seen.update(kwargs)
        raise RuntimeError("Tesseract process timeout")

    monkeypatch.setattr(layout, "ocr_engine", lambda: "tesseract-ocr")
    monkeypatch.setattr(pytesseract, "image_to_data", slow)
    doc = pypdfium2.PdfDocument(str(pdf))
    assert layout._ocr_lines(doc, 0, 1, "eng") == []
    assert seen["timeout"] == layout.OCR_PAGE_TIMEOUT_S


def test_other_tesseract_errors_still_raise(tmp_path, monkeypatch):
    import pytesseract

    pdf = tmp_path / "scan.pdf"
    write_text_pdf(pdf, [(72, 700, 12, FEE_LINE)])

    def broken(*args, **kwargs):
        raise RuntimeError("tesseract crashed")

    monkeypatch.setattr(layout, "ocr_engine", lambda: "tesseract-ocr")
    monkeypatch.setattr(pytesseract, "image_to_data", broken)
    with pytest.raises(RuntimeError, match="crashed"):
        layout._ocr_lines(pypdfium2.PdfDocument(str(pdf)), 0, 1, "eng")


def test_document_timeout_stops_workers_and_the_next_document_reads(tmp_path, monkeypatch, statement_pdf):
    monkeypatch.setenv("PCE_DOC_WORKERS", "2")
    data = statement_pdf.read_bytes()
    monkeypatch.setattr(documents, "READ_TIMEOUT_S", 0.001)  # a spawned worker alone takes longer
    with pytest.raises(documents.ReadTimeout, match="minutes to read"):
        documents.extract("statement.pdf", data)
    assert documents._POOL is None  # stopped
    monkeypatch.setattr(documents, "READ_TIMEOUT_S", 120.0)
    res, pages = documents.extract("statement.pdf", data)
    assert pages and res.facts
    documents._stop_pool()


def test_upload_rejects_a_document_that_timed_out(monkeypatch, statement_pdf):
    def too_slow(filename, data):
        raise documents.ReadTimeout("took longer than 15 minutes to read; split it or upload a clearer copy")

    monkeypatch.setattr(api.documents, "extract", too_slow)
    h = session_headers("rt-firm", "rt.analyst", "analyst")
    c = TestClient(api.app)
    pid = c.post("/api/prospects", headers=h, json={"code": "RT-1", "label": "SYNTHETIC slow file"}).json()[
        "id"
    ]
    r = c.post(
        f"/api/prospects/{pid}/documents",
        headers=h,
        files=[("files", ("statement.pdf", statement_pdf.read_bytes(), "application/pdf"))],
    ).json()["results"]
    assert r[0]["status"] == "rejected" and "minutes to read" in r[0]["error"]
