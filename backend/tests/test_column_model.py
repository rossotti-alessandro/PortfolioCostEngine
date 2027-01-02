"""Holdings read under the columns the learned model names (SC-5.86). Every table here is SYNTHETIC."""

import os
import tempfile
from decimal import Decimal
from io import BytesIO

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))
os.environ.setdefault("PCE_DATABASE_URL", f"sqlite:///{os.environ['PCE_DATA_DIR']}/t.sqlite")

import pytest
from conftest import session_headers
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas

from pce.api import app
from pce.extraction import columnmodel, columns
from pce.extraction.holdings import read_page
from pce.extraction.layout import PageInfo, read_pdf

client = TestClient(app)
A = session_headers("column-model-firm", "column.model.analyst", "analyst")

# No bank in the word lists titles its columns like this.
TITLES = ("Was Sie halten", "Menge heute", "je Einheit", "ergibt", "am Ganzen")
ROWS = [
    ("Alpha Aktienfonds", "120", "153.75", "18'450.00", "25.36"),
    ("Beta Obligationen", "75", "124.14", "9'310.50", "12.80"),
    ("Gamma Immobilien", "310", "132.51", "41'078.10", "56.47"),
    ("Delta Rohstoffe", "42", "92.98", "3'905.16", "5.37"),
]
AT = (60, 290, 360, 440, 520)


def _pdf(rows: list[tuple], at: tuple = AT, left: tuple = (0,)) -> bytes:
    """Lines of cells; the cells at the places ``left`` start there, the others end there."""
    out = BytesIO()
    c = canvas.Canvas(out, pagesize=(595, 842))
    c.setFont("Helvetica", 9)
    c.drawString(60, 800, "SYNTHETIC Auszug der Musterbank, alle Werte erfunden")
    for n, row in enumerate(rows):
        for i, text in enumerate(row):
            (c.drawString if i in left else c.drawRightString)(at[i], 740 - 16 * n, text)
    c.save()
    return out.getvalue()


def _page(*args, **kw) -> PageInfo:
    return read_pdf(_pdf(*args, **kw))[0]


def _seen(rows) -> list[tuple]:
    return [(r.name, r.quantity, r.price, r.value) for r in rows]


def _number(text: str) -> Decimal:
    return Decimal(text.replace("'", ""))


WANT = [(n, _number(q), _number(p), _number(v)) for n, q, p, v, _ in ROWS]


def test_the_model_names_columns_whose_titles_nobody_listed():
    page = _page([TITLES, *ROWS])
    roles = [c.role for c in columns.guess_columns(page)]
    assert roles == ["name", "quantity", "price", "value", "ignore"]
    assert _seen(columns.add_confirmed(page, [], [])) == WANT


def test_without_the_model_the_columns_keep_the_roles_of_their_titles(monkeypatch):
    monkeypatch.setenv("PCE_COLUMN_MODEL", "off")
    page = _page([TITLES, *ROWS])
    assert columns.guess_columns(page) == columns.find_columns(page)


def test_a_row_the_figures_do_not_prove_waits_for_a_person():
    wrong = ("Epsilon Fonds", "10", "50.00", "777.00", "1.00")
    page = _page([TITLES, *ROWS, wrong])
    assert "Epsilon Fonds" not in [r.name for r in columns.add_confirmed(page, [], [])]
    layout = columns.Layout(columns=columns.guess_columns(page), page=1)
    after = {r.name: r.proof for r in columns.add_confirmed(page, [], [layout])}
    assert after.pop("Epsilon Fonds") == "confirmed"
    assert set(after.values()) == {"product"}


@pytest.mark.parametrize("word", ["sold", "Proceeds", "Received"])
def test_a_list_of_sales_or_dividends_is_no_list_of_holdings(word):
    page = _page([("Security", "Shares", "Each", word, "Share"), *ROWS])
    assert columnmodel.guess(page, *_table(page)) is None


def _table(page: PageInfo) -> tuple:
    cols, rows = columns.find_columns(page), columns._table(page)
    return cols, [i for i, _ in rows], [[columns._text(ws, cols, c) for c in cols] for _, ws in rows]


def test_two_equal_tables_beside_each_other_are_read_as_one():
    names = [f"{n} {k}" for n in ("Alpha", "Beta", "Gamma") for k in ("Fonds", "Aktien", "Anleihe", "Gold")]
    values = [1250 + 731 * i for i in range(12)]
    cells = [(n, f"{v:,}", f"{100 * v / sum(values):.2f}") for n, v in zip(names, values, strict=True)]
    rows = [(*cells[i], *cells[i + 6]) for i in range(6)]
    page = _page([("Holding", "Worth", "Part") * 2, *rows], at=(40, 200, 260, 310, 470, 530), left=(0, 3))
    flat, lines = columns.side_by_side(page)
    assert len(flat.lines) == len(lines) > len(page.lines)
    named = [
        c.model_copy(update={"role": r})
        for c, r in zip(columns.find_columns(flat), ("name", "value", "ignore"), strict=True)
    ]
    found = columns.add_confirmed(page, read_page(page), [columns.Layout(columns=named, page=1)])
    assert {(r.name, r.value) for r in found} == {(n, Decimal(v)) for n, v in zip(names, values, strict=True)}
    assert all(r.name in page.lines[r.line].text for r in found)


def test_amounts_that_only_add_up_are_no_holdings():
    """A summary by asset class adds up to its total like a list of holdings does."""
    rows = [
        ("Liquidity", "13'884.10", "18.9"),
        ("Bonds", "21'505.00", "29.2"),
        ("Shares", "38'210.40", "51.9"),
    ]
    page = _page([("Class", "Worth", "Part"), *rows, ("Total", "73'599.50", "100.0")], at=(60, 300, 420))
    assert columns.learned_rows(page) == []


def test_the_screen_proposes_the_columns_the_model_names():
    body = {"code": "COLM-1", "label": "SYNTHETIC", "domicile": "CH"}
    pid = client.post("/api/prospects", json=body, headers=A).json()["id"]
    files = [("files", ("statement.pdf", _pdf([TITLES, *ROWS]), "application/pdf"))]
    client.post(f"/api/prospects/{pid}/documents", files=files, headers=A)
    did = client.get(f"/api/prospects/{pid}/documents", headers=A).json()[-1]["id"]
    r = client.get(f"/api/documents/{did}/pages/1/columns", headers=A).json()
    assert [c["role"] for c in r["columns"]] == ["name", "quantity", "price", "value", "ignore"]


def test_an_altered_model_file_is_refused(tmp_path, monkeypatch):
    bad = tmp_path / "columns.pkl"
    bad.write_bytes(columnmodel.MODEL.read_bytes() + b"x")
    monkeypatch.setattr(columnmodel, "_MODEL", None)
    monkeypatch.setattr(columnmodel, "MODEL", bad)
    with pytest.raises(Exception, match="not the pinned"):
        columnmodel._model()
