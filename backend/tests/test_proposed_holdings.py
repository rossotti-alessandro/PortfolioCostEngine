"""Holdings that are only likely, proposed for a person to check (SC-5.98). Every statement is SYNTHETIC."""

import os
import tempfile
from io import BytesIO

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pytest
from conftest import session_headers
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from pce.api import app
from pce.extraction import proposals
from pce.extraction.linker import ModelRefused
from pce.extraction.models import DocType
from pce.extraction.parsers import extract

client = TestClient(app)
A = session_headers("proposed-firm", "proposed.analyst", "analyst")

# names, units and values: no price, no code and no total: nothing on the page proves a row
HELD = [
    ("Azimut Trend Europe Fund A", "120", "18,450.00"),
    ("Nestle SA Registered Shares", "75", "9,310.50"),
    ("iShares Core MSCI World UCITS ETF", "310", "41,077.25"),
    ("BTP 1.35% 01/04/2030", "42", "3,905.10"),
    ("Roche Holding AG", "18", "12,640.00"),
    ("Pictet Global Bond Fund", "265", "27,300.75"),
]
MOVED = [
    ("Opening balance", "1", "18,450.00"),
    ("Deposits and credits", "14", "9,310.50"),
    ("Withdrawals and debits", "6", "41,077.25"),
    ("Dividends and interest", "9", "3,905.10"),
    ("Management fees", "2", "640.00"),
    ("Closing balance", "1", "27,300.75"),
]


TITLES = ("Security", "Units", "Market value CHF")
PRICED = [
    ("Security", "Units", "Price", "Market value CHF"),
    ("Novartis AG", "100", "95.50", "9,550.00"),
    ("ABB Ltd", "200", "41.20", "8,240.00"),
    ("Zurich Insurance Group AG", "30", "512.00", "15,360.00"),
    ("Total portfolio", "", "", "33,150.00"),
]


def _pdf(*tables: list[tuple[str, ...]]) -> bytes:
    """One table per page, its figures in columns that end at 250, 330 and 420."""
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=(595, 842))
    for rows in tables:
        c.setFont("Helvetica", 9)
        c.drawString(60, 790, "SYNTHETIC Portfolio statement, holdings as of 31.12.2025, all values invented")
        for i, (name, *figures) in enumerate(rows):
            c.drawString(60, 740 - 16 * i, name)
            for end, text in zip((250, 330, 420)[-len(figures) :], figures, strict=True):
                c.drawRightString(end, 740 - 16 * i, text)
        c.showPage()
    c.save()
    return out.getvalue()


def _positions(data: bytes) -> list:
    return [f for f in extract("statement.pdf", data)[0].facts if f.kind == "position"]


def test_likely_holdings_wait_for_a_person():
    found = _positions(_pdf([TITLES, *HELD]))
    assert [f.label for f in found] == [name for name, *_ in HELD]
    assert all(f.review.status == "needs_review" and proposals.REASON in f.review.reasons for f in found)
    assert all(f.evidence.page == 1 and f.evidence.bbox for f in found)


def test_movements_of_an_account_are_not_proposed():
    assert _positions(_pdf([("Movement", "Number", "Amount CHF"), *MOVED])) == []


def test_nothing_is_proposed_when_the_holdings_read_make_the_printed_total():
    found = _positions(_pdf(PRICED, [TITLES, *HELD]))
    assert [f.label for f in found] == [name for name, *_ in PRICED[1:4]]
    less = [*PRICED[:3], PRICED[4]]  # one is missing now
    assert len(_positions(_pdf(less, [TITLES, *HELD]))) == 2 + len(HELD)


def test_without_the_model_nothing_is_proposed(monkeypatch):
    monkeypatch.setenv("PCE_ROW_MODEL", "off")
    assert _positions(_pdf([TITLES, *HELD])) == []


def test_a_swapped_model_is_refused(monkeypatch, tmp_path):
    (tmp_path / "rows.pkl").write_bytes(b"not the model")
    monkeypatch.setattr(proposals, "MODEL", tmp_path / "rows.pkl")
    monkeypatch.setattr(proposals, "_MODEL", None)
    with pytest.raises(ModelRefused):
        proposals._model()


def test_a_few_rows_do_not_make_another_document_a_statement():
    found = extract("other.pdf", _pdf([TITLES, *HELD[:2]]), DocType.UNKNOWN)[0]
    assert [f for f in found.facts if f.kind == "position"] == []


@pytest.fixture(scope="module")
def uploaded() -> tuple[int, int]:
    made = client.post(
        "/api/prospects", json={"code": "PROP-1", "label": "SYNTHETIC", "domicile": "CH"}, headers=A
    )
    pid = made.json()["id"]
    client.post(
        f"/api/prospects/{pid}/documents",
        files=[("files", ("statement.pdf", _pdf([TITLES, *HELD]), "application/pdf"))],
        headers=A,
    )
    return pid, client.get(f"/api/prospects/{pid}/documents", headers=A).json()[-1]["id"]


def _analysis(pid: int) -> dict:
    r = client.get(f"/api/prospects/{pid}/analysis", headers=A)
    assert r.status_code == 200, r.text
    return r.json()


def test_a_proposed_holding_counts_only_when_a_person_accepts_it(uploaded):
    pid, did = uploaded
    before = _analysis(pid)
    assert before["holdings"] == [] and float(before["aum"]["total"]) == 0
    [check] = [c for c in before["checks"] if c["key"].startswith("proposed:")]
    assert check["status"] == "fail" and len(check["fact_ids"]) == len(HELD)
    assert not any(r["key"] == "holdings" for r in before["requests"])  # the statement is here already
    facts = client.get(f"/api/documents/{did}/facts", headers=A).json()
    first = next(f for f in facts if f["label"] == HELD[0][0])
    r = client.post(f"/api/facts/{first['id']}/review", json={"action": "accept"}, headers=A)
    assert r.status_code == 200, r.text
    after = _analysis(pid)
    assert [h["name"] for h in after["holdings"]] == [HELD[0][0]]
    assert float(after["aum"]["total"]) == 18450.00


def test_the_columns_of_a_proposed_table_can_be_confirmed_at_once(uploaded):
    _, did = uploaded
    url = f"/api/documents/{did}/pages/1/columns"
    seen = client.get(url, headers=A).json()
    answer = client.put(url, json={"columns": seen["columns"]}, headers=A)
    assert answer.status_code == 200
    # the five not accepted yet were in no total
    assert (answer.json()["before"], answer.json()["after"]) == (1, len(HELD))
    facts = client.get(f"/api/documents/{did}/facts", headers=A).json()
    held = [f for f in facts if f["kind"] == "position"]
    assert len(held) == len(HELD)
    assert not any(proposals.REASON in f["extra"].get("review", {}).get("reasons", []) for f in held[1:])


def test_figures_that_do_not_stand_under_each_other_are_no_list():
    from pce.extraction.columns import LIST_ROWS, _names_and_amounts
    from pce.extraction.layout import read_pdf

    out = BytesIO()
    c = canvas.Canvas(out, pagesize=(595, 842))
    for i in range(2 * LIST_ROWS):
        c.drawString(60, 800 - 16 * i, "SYNTHETIC name")
        c.drawRightString(300 if i % 2 else 500, 800 - 16 * i, "1,250.00")
    c.save()
    [page] = read_pdf(out.getvalue())
    assert _names_and_amounts(page) == []
