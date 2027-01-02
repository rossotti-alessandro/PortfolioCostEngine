"""Holdings tables read with the columns a person named (SC-5.80). Every statement here is SYNTHETIC."""

import os
import tempfile
from decimal import Decimal
from io import BytesIO

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pypdf
import pytest
from conftest import session_headers
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from sqlalchemy import func, select

from pce.api import SessionFactory, app
from pce.db import TableLayout
from pce.extraction.columns import Layout, confirmed, find_columns, read_rows, unread
from pce.extraction.holdings import read_page
from pce.extraction.layout import read_pdf
from pce.extraction.models import DocType, DocumentProfile
from pce.extraction.parsers import _add_titled_holdings

client = TestClient(app)
A = session_headers("columns-firm", "columns.analyst", "analyst")
S = session_headers("columns-firm", "columns.senior", "senior")
V = session_headers("columns-firm", "columns.viewer", "viewer")
OTHER = session_headers("columns-other", "columns.other", "analyst")

# No price is printed, so nothing on the page proves a row.
TITLES = ("Position", "Stand", "Betrag CHF")
ROWS = [
    ("Alpha Aktienfonds", "120", "18'450.00"),
    ("Beta Obligationen", "75", "9'310.50"),
    ("Gamma Immobilien", "310", "41'077.25"),
    ("Delta Rohstoffe", "42", "3'905.10"),
]
TOTAL = ("Total", "", "72'742.85")


def _pdf(*pages: tuple, shift: float = 0) -> bytes:
    """One table per page: (titles or None, rows). Names start at 60, figures end at 300 and 420."""
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=(595, 842))
    for titles, rows in pages:
        c.setFont("Helvetica", 9)
        c.drawString(60, 790, "SYNTHETIC Vermoegensauszug, Depot der Musterbank, alle Werte erfunden")
        y = 740
        for name, quantity, value in ([titles] if titles else []) + rows:
            c.drawString(60 + shift, y, name)
            c.drawRightString(300 + shift, y, quantity)
            c.drawRightString(420 + shift, y, value)
            y -= 16
        c.showPage()
    c.save()
    return out.getvalue()


def _named(page) -> list:
    found = find_columns(page)
    assert len(found) == 3
    for column, role in zip(found, ("name", "quantity", "value"), strict=True):
        column.role = role
    return found


def _values(rows) -> list[str]:
    return [str(r.value) for r in rows]


WANT = ["18450.00", "9310.50", "41077.25", "3905.10"]


def test_named_columns_read_the_rows_the_page_does_not_prove():
    [page] = read_pdf(_pdf((TITLES, [*ROWS, TOTAL])))
    assert read_page(page) == []
    rows = read_rows(page, _named(page))
    assert _values(rows) == WANT  # the total is no row
    assert (rows[0].name, rows[0].quantity, rows[0].price) == ("Alpha Aktienfonds", Decimal(120), None)
    assert {r.proof for r in rows} == {"confirmed"}


def test_a_cell_with_two_figures_or_no_figure_gives_no_row():
    rows = [
        *ROWS,
        ("Epsilon Fonds", "10", "160 56,89"),
        ("Zeta Fonds", "10", "n/a"),
        ("Eta Fonds", "", "5.00"),
    ]
    [page] = read_pdf(_pdf((TITLES, rows)))
    assert _values(read_rows(page, _named(page))) == WANT


def test_the_columns_are_found_again_where_the_same_titles_stand():
    [page] = read_pdf(_pdf((TITLES, ROWS)))
    layout = [Layout(columns=_named(page))]
    [moved] = read_pdf(_pdf((TITLES, ROWS), shift=40))
    assert _values(read_rows(moved, confirmed(moved, layout).columns)) == WANT
    for titles in (("Position", "Stand", "Kosten CHF pro Jahr"), ("Position", "Betrag CHF", "Stand"), None):
        [other] = read_pdf(_pdf((titles, ROWS)))
        assert confirmed(other, layout) is None


def test_only_the_same_document_goes_on_without_titles():
    first, second = read_pdf(_pdf((TITLES, ROWS), (None, ROWS)))
    columns = _named(first)
    assert confirmed(second, [Layout(columns=columns)]) is None
    assert _values(read_rows(second, confirmed(second, [Layout(columns=columns, page=1)]).columns)) == WANT


def test_one_page_is_read_as_in_the_whole_document():
    data = _pdf((TITLES, ROWS), (None, ROWS[:2]))
    assert read_pdf(data, only=2) == read_pdf(data)[1:]
    assert read_pdf(data, only=3) == []


def _client(code: str, headers: dict) -> int:
    r = client.post(
        "/api/prospects", json={"code": code, "label": "SYNTHETIC", "domicile": "CH"}, headers=headers
    )
    assert r.status_code == 201, r.text
    return r.json()["id"]


def _upload(pid: int, data: bytes, headers: dict) -> int:
    files = [("files", ("statement.pdf", data, "application/pdf"))]
    client.post(f"/api/prospects/{pid}/documents", files=files, headers=headers)
    return client.get(f"/api/prospects/{pid}/documents", headers=headers).json()[-1]["id"]


def _positions(did: int, headers: dict) -> list[dict]:
    facts = client.get(f"/api/documents/{did}/facts", headers=headers).json()
    return [f for f in facts if f["kind"] == "position"]


@pytest.fixture(scope="module")
def taught() -> tuple[int, int]:
    """A client whose statement was read again with the columns an analyst named."""
    pid = _client("COL-1", A)
    did = _upload(pid, _pdf((TITLES, ROWS)), A)
    assert _positions(did, A) == []
    url = f"/api/documents/{did}/pages/1/columns"
    seen = client.get(url, headers=A).json()
    assert seen["layout"] is None and [c["samples"][0] for c in seen["columns"]] == list(ROWS[0])
    for column, role in zip(seen["columns"], ("name", "quantity", "value"), strict=True):
        column["role"] = role
    assert client.put(url, json={"columns": seen["columns"]}, headers=V).status_code == 403
    assert client.put(url, json={"columns": seen["columns"]}, headers=OTHER).status_code == 404
    r = client.put(url, json={"columns": seen["columns"]}, headers=A)
    assert r.status_code == 200, r.text
    assert {k: r.json()[k] for k in ("before", "after", "to_review")} == {
        "before": 0,
        "after": 4,
        "to_review": 4,
    }
    return pid, did


def test_the_document_is_read_again_and_every_unproven_row_waits_for_a_person(taught):
    pid, did = taught
    found = _positions(did, A)
    assert [f["value"] for f in found] == WANT
    assert all("columns_confirmed" in f["extra"]["review"]["reasons"] for f in found)
    seen = client.get(f"/api/documents/{did}/pages/1/columns", headers=A).json()
    assert (seen["layout"]["by"], seen["layout"]["here"]) == ("columns.analyst", True)
    assert [x["samples"][0] for x in seen["columns"]] == list(ROWS[0])
    assert 0 < seen["top"] < seen["bottom"] < 1 and seen["needed"] == [["value"], ["name", "code"]]
    events = client.get(f"/api/prospects/{pid}/audit", headers=A).json()
    assert any(e["action"] == "document.columns_confirmed" for e in events)
    [doc] = client.get(f"/api/prospects/{pid}/documents", headers=A).json()
    assert doc["profile"]["named_tables"] == [1]  # so the choice can be found and changed (SC-8.62)


def test_no_figure_of_the_client_is_stored_with_the_layout(taught):
    with SessionFactory() as db:
        [row] = db.scalars(select(TableLayout).where(TableLayout.document_id == taught[1])).all()
        assert "18'450" not in str(row.columns) and not any(c.get("samples") for c in row.columns)


def test_the_next_statement_is_read_by_the_same_firm_only(taught):
    march = _pdf((TITLES, [(n, q, "1" + v) for n, q, v in ROWS]))
    assert len(_positions(_upload(_client("COL-2", A), march, A), A)) == len(ROWS)
    assert _positions(_upload(_client("COL-3", OTHER), march, OTHER), OTHER) == []


@pytest.mark.parametrize("roles", ["name quantity price", "value value name", "ignore quantity value"])
def test_a_table_without_names_or_values_is_refused(taught, roles):
    url = f"/api/documents/{taught[1]}/pages/1/columns"
    columns = [{"left": i / 9, "right": i / 9 + 0.1, "role": r} for i, r in enumerate(roles.split())]
    assert client.put(url, json={"columns": columns}, headers=A).status_code == 422
    assert client.get(url.replace("/1/", "/9/"), headers=A).status_code == 404


def test_the_layout_goes_with_its_client():
    pid = _client("COL-9", A)
    did = _upload(pid, _pdf((TITLES, ROWS[:3])), A)
    columns = client.get(f"/api/documents/{did}/pages/1/columns", headers=A).json()["columns"]
    r = client.put(f"/api/documents/{did}/pages/1/columns", json={"columns": columns}, headers=A)
    assert r.status_code == 200, r.text
    r = client.delete(f"/api/prospects/{pid}", params={"confirm": "COL-9", "reason": "no_mandate"}, headers=S)
    assert r.status_code == 200, r.text
    with SessionFactory() as db:
        left = select(func.count()).select_from(TableLayout).where(TableLayout.prospect_id == pid)
        assert db.scalar(left) == 0


def test_a_wrong_lesson_can_be_forgotten_by_the_firm_that_gave_it():
    did = _upload(_client("COL-5", A), _pdf((("Titel", "Menge", "Endwert"), ROWS)), A)
    url = f"/api/documents/{did}/pages/1/columns"
    columns = client.get(url, headers=A).json()["columns"]
    lid = client.put(url, json={"columns": columns}, headers=A).json()["layout_id"]
    assert client.delete(f"/api/table-layouts/{lid}", headers=OTHER).status_code == 404
    assert client.delete(f"/api/table-layouts/{lid}", headers=V).status_code == 403
    assert client.delete(f"/api/table-layouts/{lid}", headers=A).status_code == 200
    client.post(f"/api/documents/{did}/reread", headers=A)
    assert not any("columns_confirmed" in f["extra"]["review"]["reasons"] for f in _positions(did, A))


@pytest.mark.parametrize(
    ("titles", "read", "want"),
    [
        (("Position", "Anzahl", "Kurswert"), 0, True),
        (("Position", "Anzahl", "Kurswert"), 3, False),
        (("Position", "Seite", "Punkte"), 0, False),
        (("Buchung", "Anzahl", "Kurswert"), 0, False),
    ],
)
def test_a_page_says_when_its_holdings_table_was_not_read(titles, read, want):
    [page] = read_pdf(_pdf((titles, ROWS)))
    assert unread(page, read) is want


# (title of the value column, meaning given to the currency column, currency of the four rows)
CURRENCIES = [
    ("Endwert", "currency", ["EUR", "CHF", "USD", "EUR"]),
    ("Endwert", "ignore", [None, "CHF", None, None]),
    ("Endwert CHF", "currency", ["CHF"] * 4),  # the title says what the values are in
]


@pytest.mark.parametrize(("title", "role", "want"), CURRENCIES)
def test_a_value_never_takes_a_currency_the_row_contradicts(title, role, want):
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=(595, 842))
    c.setFont("Helvetica", 9)
    c.drawString(60, 790, "SYNTHETIC Vermoegensauszug der Musterbank, Depot in CHF")
    rows = [(n, coin, v) for (n, _, v), coin in zip(ROWS, ("EUR", "CHF", "USD", "EUR"), strict=True)]
    for i, (name, coin, value) in enumerate([("Position", "Whg", title), *rows]):
        c.drawString(60, 740 - 16 * i, name)
        c.drawString(260, 740 - 16 * i, coin)
        c.drawRightString(420, 740 - 16 * i, value)
        c.drawRightString(500, 740 - 16 * i, "Anteil" if i == 0 else f"{i}.50")
    c.save()
    [page] = read_pdf(out.getvalue())
    found = find_columns(page)
    assert [x.role for x in found][1] == "currency"
    found[0].role, found[1].role, found[2].role = "name", role, "value"
    prof = DocumentProfile(doc_type=DocType.PORTFOLIO_STATEMENT, type_score=1, currency="CHF")
    facts = _add_titled_holdings([page], prof, [], [Layout(columns=found, page=1)])
    assert [f.currency for f in facts] == want
    assert [("currency_unclear" in f.review.reasons) for f in facts] == [w is None for w in want]


def test_a_page_stored_sideways_gives_places_as_it_is_shown():
    writer = pypdf.PdfWriter(clone_from=pypdf.PdfReader(BytesIO(_pdf((TITLES, ROWS)))))
    page = writer.pages[0]
    page.add_transformation(pypdf.Transformation().rotate(90).translate(842, 0))  # drawn on its side
    page.mediabox = page.cropbox = pypdf.generic.RectangleObject((0, 0, 842, 595))
    page.rotate(90)  # and turned back by the viewer
    out = BytesIO()
    writer.write(out)
    [turned] = read_pdf(out.getvalue())
    [plain] = read_pdf(_pdf((TITLES, ROWS)))
    assert (turned.width, turned.height) == (595, 842)
    for a, b in zip(find_columns(turned), find_columns(plain), strict=True):
        assert (a.x0, a.x1, a.title) == (pytest.approx(b.x0, abs=1), pytest.approx(b.x1, abs=1), b.title)


def test_columns_without_titles_serve_this_document_only():
    [page] = read_pdf(_pdf((None, ROWS)))
    columns = [c.model_copy(update={"title": ""}) for c in _named(page)]
    assert confirmed(page, [Layout(columns=columns)]) is None
    assert _values(read_rows(page, confirmed(page, [Layout(columns=columns, page=1)]).columns)) == WANT


def test_a_page_without_a_table_answers_with_no_columns(statement_pdf):
    did = _upload(_client("COL-6", A), statement_pdf.read_bytes(), A)
    r = client.get(f"/api/documents/{did}/pages/1/columns", headers=A)
    assert r.status_code == 200 and r.json()["columns"] == []
