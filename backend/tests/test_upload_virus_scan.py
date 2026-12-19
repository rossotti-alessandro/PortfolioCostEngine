"""Virus scan of uploads through clamd's INSTREAM protocol (SC-11.23). SYNTHETIC files only."""

import os
import shutil
import socket
import struct
import tempfile
import threading

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pytest
from conftest import session_headers
from fastapi.testclient import TestClient

from pce import antivirus
from pce.api import app

# The standard EICAR anti-virus test file: harmless, detected by every scanner. Built at run time so this
# source file itself is not flagged by scanners on developer machines or code hosts.
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$" + b"EICAR-STANDARD-" + b"ANTIVIRUS-TEST-FILE!$H+H*"


def fake_clamd(answer_for) -> tuple[int, list[bytes]]:
    """A one-thread clamd that reassembles INSTREAM chunks and replies with ``answer_for(data)``."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    got: list[bytes] = []

    def serve() -> None:
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            with conn:
                f = conn.makefile("rb")
                assert f.read(10) == b"zINSTREAM\0"
                data = b""
                while n := struct.unpack("!L", f.read(4))[0]:
                    data += f.read(n)
                got.append(data)
                conn.sendall(answer_for(data) + b"\0")

    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1], got


def pdf(text: bytes = b"") -> bytes:
    return b"%PDF-1.4\n% SYNTHETIC\n" + text + b"\n%%EOF\n"


def upload(c: TestClient, h: dict, pid: int, data: bytes) -> dict:
    files = [("files", ("statement.pdf", data, "application/pdf"))]
    return c.post(f"/api/prospects/{pid}/documents", headers=h, files=files).json()["results"][0]


_codes = iter(range(1, 1000))


@pytest.fixture
def client():
    h = session_headers("av-firm", "av.analyst", "analyst")
    c = TestClient(app)
    body = {"code": f"AV-{next(_codes)}", "label": "SYNTHETIC virus scan"}
    pid = c.post("/api/prospects", headers=h, json=body).json()["id"]
    return c, h, pid


def test_found_file_is_refused_and_not_stored(client, monkeypatch):
    port, got = fake_clamd(lambda d: b"stream: Eicar-Test-Signature FOUND" if EICAR in d else b"stream: OK")
    monkeypatch.setenv("PCE_CLAMD", f"127.0.0.1:{port}")
    c, h, pid = client
    r = upload(c, h, pid, pdf(EICAR))
    assert r["status"] == "rejected" and "found Eicar-Test-Signature" in r["error"]
    assert c.get(f"/api/prospects/{pid}/documents", headers=h).json() == []
    assert EICAR in got[0]  # the whole file reached the scanner


def test_clean_file_is_stored_and_no_scan_when_unset(client, monkeypatch, statement_pdf):
    port, got = fake_clamd(lambda d: b"stream: OK")
    monkeypatch.setenv("PCE_CLAMD", f"127.0.0.1:{port}")
    c, h, pid = client
    assert upload(c, h, pid, statement_pdf.read_bytes()).get("document_id")
    assert len(got) == 1
    monkeypatch.delenv("PCE_CLAMD")
    assert antivirus.scan(pdf()) is None


def test_unreachable_scanner_refuses_the_upload(client, monkeypatch):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens there now
    monkeypatch.setenv("PCE_CLAMD", f"127.0.0.1:{port}")
    c, h, pid = client
    r = upload(c, h, pid, pdf(b"another"))
    assert r["status"] == "rejected" and "virus scanner unavailable" in r["error"]
    assert c.get(f"/api/prospects/{pid}/documents", headers=h).json() == []


@pytest.mark.skipif(
    not os.path.exists("/var/run/clamav/clamd.ctl") and not shutil.which("clamd"), reason="no clamd"
)
def test_real_clamd_finds_eicar(monkeypatch):
    addr = os.environ.get("PCE_TEST_CLAMD", "127.0.0.1:3310")
    monkeypatch.setenv("PCE_CLAMD", addr)
    try:
        found = antivirus.scan(EICAR)
    except antivirus.ScannerUnavailable:
        pytest.skip(f"clamd not listening on {addr}")
    assert found and "eicar" in found.lower()
    assert antivirus.scan(pdf(b"clean")) is None
