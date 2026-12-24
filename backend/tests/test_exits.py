"""A planted SYNTHETIC client goes through the app; every way out is then searched for their data (SC-11.26).

Ways out: log files, error alerts, AI traces, the hosted model call and the client report. The report keeps
the client's name and hides bank numbers (Ale, 2026-11-27)."""

import io
import json
import logging
import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import httpx
import pypdfium2
import pytest
from conftest import session_headers, write_text_pdf
from fastapi.testclient import TestClient

from pce import egress, pii_names
from pce.ai import providers
from pce.api import app
from pce.db import data_dir

NAME, IBAN, MAIL = "Marco Bernasconi", "CH93 0076 2011 6238 5295 7", "marco.bernasconi@example.com"
_codes = iter(range(1, 100))
PLANTED = ("Bernasconi", "0076 2011", "00762011", MAIL)
LINES = [
    (72, 780, 14, "SYNTHETIC DEMO BANK - Statement"),
    (72, 740, 10, f"Account holder: {NAME}"),
    (72, 720, 10, f"IBAN {IBAN}   {MAIL}"),
    (72, 700, 10, f"Custody fee charged to {NAME} 0.25% p.a., minimum CHF 300.00"),
]


@pytest.fixture
def planted(tmp_path, monkeypatch):
    sent: list[bytes] = []

    def model(req: httpx.Request) -> httpx.Response:
        sent.append(req.content)
        reply = "The custody fee is 0.25% p.a. [1]."
        return httpx.Response(200, json={"content": [{"type": "text", "text": reply}], "usage": {}})

    real = egress.client
    monkeypatch.setattr(egress, "client", lambda **kw: real(transport=httpx.MockTransport(model), **kw))
    h = session_headers("exit-firm", "exit.analyst", "analyst")
    c = TestClient(app, raise_server_exceptions=False)
    made = c.post("/api/prospects", headers=h, json={"code": f"EXIT-{next(_codes)}", "label": NAME})
    assert made.status_code == 201, made.text
    pid = made.json()["id"]
    pdf = tmp_path / "s.pdf"
    write_text_pdf(pdf, LINES)
    files = [("files", (f"{NAME}.pdf", pdf.read_bytes(), "application/pdf"))]
    assert c.post(f"/api/prospects/{pid}/documents", headers=h, files=files).status_code == 200
    return c, h, pid, sent


def _found(text: str) -> list[str]:
    return [p for p in PLANTED if p.lower() in text.lower()]


def test_logs_traces_and_alerts_hold_no_client_data(planted, monkeypatch, caplog):
    c, h, pid, _ = planted
    caplog.set_level(logging.DEBUG, logger="pce")
    monkeypatch.setenv("PCE_QA_MODEL", "openai:local@http://127.0.0.1:8091/v1")
    question = {"question": f"custody fee of {NAME}"}
    assert (
        c.post(f"/api/prospects/{pid}/ask", headers=h, json=question).status_code == 500
    )  # wrong reply shape
    logging.getLogger("pce.test").error("read failed for %s", NAME)  # an error whose text names the client
    files = [data_dir() / n for n in ("ai-traces.jsonl", "errors.jsonl")]
    written = "".join(f.read_text(encoding="utf-8") for f in files)
    assert "qa.read" in written and "pce.test" in written
    assert _found(written) == []
    assert _found("".join(r.getMessage() for r in caplog.records if r.name != "pce.test")) == []


@pytest.mark.skipif(not pii_names.available(), reason="pii extra or weights not installed")
def test_hosted_model_receives_masked_text(planted, monkeypatch):
    c, h, pid, sent = planted
    monkeypatch.setenv("PCE_QA_MODEL", "anthropic:claude-opus-5-6")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("PCE_ALLOW_EXTERNAL_AI", "true")
    r = c.post(f"/api/prospects/{pid}/ask", headers=h, json={"question": f"custody fee of {NAME}"})
    assert r.json()["status"] == "answered", r.text
    body = b"".join(sent).decode()
    assert "[NAME_1]" in body and "0.25%" in body and _found(body) == []


def test_hosted_model_receives_nothing_without_name_masking(planted, monkeypatch):
    c, h, pid, sent = planted
    monkeypatch.setenv("PCE_QA_MODEL", "anthropic:claude-opus-5-6")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    monkeypatch.setenv("PCE_ALLOW_EXTERNAL_AI", "true")
    monkeypatch.setattr(providers, "masking_available", lambda: False)
    assert c.post(f"/api/prospects/{pid}/ask", headers=h, json={"question": "custody fee"}).status_code == 409
    assert sent == []


def test_client_report_keeps_the_name_and_hides_bank_numbers(planted):
    c, h, pid, _ = planted
    r = c.get(f"/api/prospects/{pid}/report.pdf", headers=h)
    assert r.status_code == 200, r.text
    doc = pypdfium2.PdfDocument(io.BytesIO(r.content))
    text = " ".join(p.get_textpage().get_text_range() for p in doc)
    assert "Bernasconi" in text and _found(text) == ["Bernasconi"]
    assert json.dumps(IBAN) not in text
