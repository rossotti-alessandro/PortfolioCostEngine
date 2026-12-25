"""Shared fixtures: a tiny hand-built PDF so tests need no PDF-writing library."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Set, not defaulted: a parallel worker inherits the first process's environment but needs its own database.
os.environ["PCE_DATA_DIR"] = tempfile.mkdtemp(prefix="pce-test-")
os.environ["PCE_DATABASE_URL"] = f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite"
if _server := os.environ.get(
    "PCE_TEST_POSTGRES"
):  # the same tests on PostgreSQL (SC-11.41): postgresql://u@host/db
    from sqlalchemy import create_engine, make_url, text

    _name = Path(os.environ["PCE_DATA_DIR"]).name.replace("-", "_").lower()
    _url = make_url(_server).set(drivername="postgresql+pg8000")
    with create_engine(_url, isolation_level="AUTOCOMMIT").connect() as _c:
        _c.execute(text(f'CREATE DATABASE "{_name}"'))
    os.environ["PCE_DATABASE_URL"] = _url.set(database=_name).render_as_string(hide_password=False)
# Before any pce import: a fixed signing key, and plain-HTTP cookies so TestClient keeps them.
os.environ.setdefault("PCE_SECRET_KEY", "test-only-signing-key-" + "x" * 32)
os.environ.setdefault("PCE_COOKIE_SECURE", "0")
os.environ.setdefault("PCE_PUBLIC_ISIN_LOOKUP", "0")  # tests never call public registers (SC-6.3)
os.environ.setdefault("PCE_REFERENCE_FX", "0")  # tests never call the ECB (SC-7.11)
os.environ.setdefault("PCE_SEARCH_MODELS", "off")  # same answers with or without the models on disk (SC-21.4)
os.environ.setdefault(
    "PCE_RATE_LIMIT_SCALE", "0"
)  # the suite fires thousands of calls; test_rate_limits turns budgets on

FEE_LINE = "Custody fee 0.25% p.a. CHF 1,250.00"


def write_text_pdf(path: Path, lines: list[tuple[float, float, int, str]]) -> None:
    """Write a one-page A4 PDF with Helvetica text lines given as (x, y_from_bottom, size, text)."""
    content = "".join(
        f"BT /F1 {size} Tf {x} {y} Td ({text.replace('(', r'\\(').replace(')', r'\\)')}) Tj ET\n"
        for x, y, size, text in lines
    ).encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)
    path.write_bytes(bytes(out))


@pytest.fixture
def statement_pdf(tmp_path: Path) -> Path:
    """A synthetic one-page statement with a custody fee line."""
    pdf = tmp_path / "statement.pdf"
    write_text_pdf(pdf, [(72, 742, 14, "SYNTHETIC DEMO STATEMENT"), (72, 702, 12, FEE_LINE)])
    return pdf


def session_headers(tenant: str, user: str, role: str) -> dict[str, str]:
    """Headers of a signed-in user holding exactly one role: session cookie, CSRF token, X-Role."""
    from pce import auth, security

    acc = auth.add_account(user, "correct horse battery staple", tenant, (role,))
    token = auth.issue_session(acc)
    return {
        "Cookie": f"{security.SESSION_COOKIE}={token}",
        security.CSRF_HEADER: auth.csrf_token(token),
        "X-Role": role,
    }


def pytest_configure() -> None:
    """One ONNX thread per parallel test worker: every OCR engine otherwise takes all CPUs and they fight."""
    if "PYTEST_XDIST_WORKER" not in os.environ:
        return
    import onnxruntime

    class OneThread(onnxruntime.SessionOptions):
        def __init__(self) -> None:
            super().__init__()
            self.intra_op_num_threads = 1

    onnxruntime.SessionOptions = OneThread
