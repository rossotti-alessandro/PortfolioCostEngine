"""Table-model grids as a context source for labels (SYNTHETIC grids built in code; the model never runs)."""

from __future__ import annotations

import hashlib
import io
import json

from reportlab.pdfgen import canvas

from pce.extraction import tablemodel
from pce.extraction.layout import read_pdf
from pce.extraction.models import DocType, Evidence, Fact
from pce.extraction.parsers import extract
from pce.extraction.tablemodel import Grid, GridCell, PageGrids, Text


def _cell(text: str, r: int, c: int, kind: str = "", span: int = 1) -> GridCell:
    """A cell of a SYNTHETIC grid: columns 100 pt wide from x=50, rows 10 pt high from y=100."""
    return GridCell(
        text,
        (50 + 100 * c, 100 + 10 * r, 50 + 100 * (c + span) - 2, 108 + 10 * r),
        r,
        r + 1,
        c,
        c + span,
        kind,
    )


def _synthetic_page() -> PageGrids:
    """SYNTHETIC cost table: a two-level column header, a section row, a row label printed once beside a
    "%" line and a "€" line, and the unit in a cell of its own."""
    cells = [
        _cell("ESTIMATED YEARLY COSTS", 0, 2, "col_header", span=2),
        _cell("OF THE SERVICE", 1, 2, "col_header"),
        _cell("OF THE INSTRUMENTS", 1, 3, "col_header"),
        _cell("LINE VALUE", 2, 0, "row_section", span=4),
        _cell("%", 3, 1),
        _cell("0,80", 3, 2),
        _cell("0,15", 3, 3),
        _cell("Prudent", 4, 0, "row_header"),
        _cell("€", 4, 1),
        _cell("8.000", 4, 2),
        _cell("1.500", 4, 3),
    ]
    # the model files the label under the "€" line; on the page it is printed between the two lines
    cells[7] = GridCell("Prudent", (50, 135, 148, 143), 4, 5, 0, 1, "row_header")
    grid = Grid((50, 100, 450, 150), 5, 4, tuple(cells))
    return PageGrids([grid], [Text("section_header", "Mandate costs SYNTHETIC", (50, 80, 300, 90))])


def _fact(value: str, bbox: list[float], label: str, field: str = "amount") -> Fact:
    return Fact(
        key=f"k:{value}",
        kind="fee_mention",
        field=field,
        label=label,
        value=value,
        extra={"unit": ""},
        evidence=Evidence(page=1, bbox=bbox, snippet=label),
    )


def test_context_gives_all_header_levels_section_row_label_and_unit():
    page = _synthetic_page()
    ctx = tablemodel.context(page, (355, 130, 375, 138))  # "0,15" on the "%" line
    assert ctx is not None
    assert ctx.title == "Mandate costs SYNTHETIC"
    assert ctx.section == "LINE VALUE"
    assert ctx.rows == ("Prudent",)  # taken from the line below: the label is printed once for both
    assert ctx.columns == ("ESTIMATED YEARLY COSTS", "OF THE INSTRUMENTS")
    assert ctx.unit == "%"
    assert tablemodel.context(page, (255, 140, 280, 148)).unit == "€"
    assert tablemodel.context(page, (500, 500, 520, 508)) is None  # outside every grid
    assert tablemodel.context(page, (255, 110, 280, 118)) is None  # a header cell is no figure


def test_enrich_adds_missing_header_words_and_keeps_the_rule_label():
    page = _synthetic_page()
    rate = _fact("0.15", [355, 130, 375, 138], "Prudent | OF THE INSTRUMENTS")
    amount = _fact("1500", [355, 140, 375, 148], "Prudent | OF THE INSTRUMENTS")
    outside = _fact("7", [500, 500, 520, 508], "Courtage")
    position = _fact("9", [255, 140, 280, 148], "Holding").model_copy(update={"kind": "position"})
    assert tablemodel.enrich([rate, amount, outside, position], {1: page}) == 2
    assert rate.label == (
        "Mandate costs SYNTHETIC › LINE VALUE › Prudent | OF THE INSTRUMENTS | ESTIMATED YEARLY COSTS"
    )
    assert rate.extra["label_rule"] == "Prudent | OF THE INSTRUMENTS"
    # the unit printed once in the row types the bare figure; the value itself is never touched
    assert (rate.field, rate.value, rate.currency) == ("rate_pct", "0.15", None)
    assert (amount.field, amount.value, amount.currency) == ("amount", "1500", "EUR")
    assert (outside.label, outside.extra) == ("Courtage", {"unit": ""})
    assert position.label == "Holding"


def test_enrich_never_retypes_a_figure_that_prints_its_own_unit():
    page = _synthetic_page()
    f = _fact("0.15", [355, 130, 375, 138], "Prudent")
    f.currency = "CHF"
    tablemodel.enrich([f], {1: page})
    assert (f.field, f.currency) == ("amount", "CHF")


def test_model_is_off_by_default_and_cache_mode_reads_only_stored_grids(tmp_path, monkeypatch):
    data = b"%PDF-1.4 SYNTHETIC"
    monkeypatch.delenv("PCE_TABLE_MODEL", raising=False)
    monkeypatch.setenv("PCE_TABLE_MODEL_CACHE", str(tmp_path))
    stored = {
        "pages": {
            "1": {
                "tables": [
                    {
                        "bbox": [50, 100, 450, 150],
                        "rows": 1,
                        "cols": 1,
                        "cells": [
                            {
                                "text": "1",
                                "bbox": [50, 100, 60, 108],
                                "r0": 0,
                                "r1": 1,
                                "c0": 0,
                                "c1": 1,
                                "kind": "",
                            }
                        ],
                    }
                ],
                "texts": [{"kind": "title", "text": "SYNTHETIC", "bbox": [50, 80, 90, 90]}],
            }
        }
    }
    (tmp_path / f"{hashlib.sha256(data).hexdigest()}.json").write_text(json.dumps(stored))
    assert not tablemodel.available()
    assert tablemodel.grids(data, [1]) == {}  # off: a stored grid is not used either
    monkeypatch.setenv("PCE_TABLE_MODEL", "cache")
    assert not tablemodel.available()  # cache mode never runs the model
    assert tablemodel.grids(b"%PDF-1.4 SYNTHETIC other", [1]) == {}
    assert tablemodel.grids(data, [2]) == {}  # only the pages asked for
    page = tablemodel.grids(data, [1])[1]
    assert page.tables[0].cells[0].text == "1" and page.texts[0].text == "SYNTHETIC"


def test_locate_reports_a_grid_figure_the_rules_left_out_for_review_only():
    """SYNTHETIC: figures in body cells under fee headers that no fact covers become review-only facts,
    labelled by the grid; a covered figure, one outside the grid and one under no fee word do not."""
    from pce.extraction.layout import Cell, Line, PageInfo

    page = _synthetic_page()
    lines = [
        Line(
            1,
            [
                Cell("%", (150, 130, 155, 138)),
                Cell("0,80", (255, 130, 275, 138)),
                Cell("0,15", (355, 130, 375, 138)),
            ],
            "pdfplumber-text",
        ),
        Line(1, [Cell("Courtage 0,30 %", (50, 500, 150, 508))], "pdfplumber-text"),
    ]
    info = PageInfo(1, 595, 842, "pdfplumber-text", lines)
    covered = _fact("0.80", [255, 130, 275, 138], "Prudent", "rate_pct")
    got = tablemodel.locate([info], {1: page}, [covered])
    assert [(f.value, f.field, f.label) for f in got] == [
        (
            "0.15",
            "rate_pct",
            "Mandate costs SYNTHETIC › LINE VALUE › Prudent | ESTIMATED YEARLY COSTS | OF THE INSTRUMENTS",
        )
    ]
    assert got[0].review.status == "needs_review" and got[0].review.reasons == ["table_model_only"]
    assert got[0].evidence.bbox == [355, 130, 375, 138]
    # the same grid under headers that name no fee: nothing is reported
    plain = PageGrids(
        [
            Grid(
                page.tables[0].bbox,
                5,
                4,
                tuple(
                    GridCell(c.text.replace("COSTS", "FIGURES"), c.bbox, c.r0, c.r1, c.c0, c.c1, c.kind)
                    for c in page.tables[0].cells
                ),
            )
        ],
        [],
    )
    assert tablemodel.locate([info], {1: plain}, [covered]) == []


def test_first_row_is_the_header_where_the_model_marked_none_and_price_list_cells_are_prices():
    """SYNTHETIC price grid without a fee word and without marked headers: "Coin | 25 EUR | 20 EUR"."""
    from pce.extraction.layout import Cell, Line, PageInfo

    cells = [
        _cell("EUR / unit", 0, 0),
        _cell("1 - 10 units", 0, 1),
        _cell("11 - 25 units", 0, 2),
        _cell("Coin", 1, 0),
        _cell("25 EUR", 1, 1),
        _cell("20 EUR", 1, 2),
    ]
    page = PageGrids(
        [Grid((50, 100, 350, 120), 2, 3, tuple(cells))],
        [Text("section_header", "Gold appraisal", (50, 80, 200, 90))],
    )
    ctx = tablemodel.context(page, (150, 110, 180, 118))
    assert (ctx.rows, ctx.columns) == (("Coin",), ("1 - 10 units",))
    assert ctx.stub == ("EUR / unit",)  # the header over the row headers says what the rows are
    assert tablemodel.context(page, (150, 100, 180, 108)) is None  # the header row holds no figure
    line = Line(
        1,
        [
            Cell("Coin", (50, 110, 70, 118)),
            Cell("25 EUR", (150, 110, 180, 118)),
            Cell("20 EUR", (250, 110, 280, 118)),
        ],
        "pdfplumber-text",
    )
    info = PageInfo(1, 595, 842, "pdfplumber-text", [line])
    assert tablemodel.locate([info], {1: page}, []) == []  # no fee word, not known to be a price list
    got = tablemodel.locate([info], {1: page}, [], price_list=True)
    assert [(f.value, f.currency, f.label) for f in got] == [
        ("25", "EUR", "Gold appraisal › EUR / unit › Coin | 1 - 10 units"),
        ("20", "EUR", "Gold appraisal › EUR / unit › Coin | 11 - 25 units"),
    ]
    assert all(f.review.status == "needs_review" for f in got)
    # a two-column list "service | price" has no column header at all: the row header is enough there
    bare = PageGrids([Grid((50, 100, 350, 120), 1, 3, tuple(cells[3:]))], [])
    assert [f.label for f in tablemodel.locate([info], {1: bare}, [], price_list=True)] == ["Coin", "Coin"]


def test_bare_percent_sub_header_is_the_unit_of_its_column():
    """SYNTHETIC cost illustration: each title heads a currency column and a "%" column. The lowest
    column header is the bare unit, so a bare figure under "%" is a rate; one under "USD" is not."""
    cells = [
        _cell("SYNTHETIC ongoing charges", 0, 1, "col_header", span=2),
        _cell("USD", 1, 1, "col_header"),
        _cell("%", 1, 2, "col_header"),
        _cell("YEAR 1", 2, 0, "row_header"),
        _cell("40,000", 2, 1),
        _cell("0.80", 2, 2),
    ]
    page = PageGrids([Grid((50, 100, 350, 130), 3, 3, tuple(cells))], [])
    assert tablemodel.context(page, (255, 120, 275, 128)).unit == "%"
    assert tablemodel.context(page, (155, 120, 185, 128)).unit == ""
    rate = _fact("0.80", [255, 120, 275, 128], "YEAR 1")
    tablemodel.enrich([rate], {1: page})
    assert rate.field == "rate_pct"


def _printed(number: int, *texts: str):
    from pce.extraction.layout import Cell, Line, PageInfo

    lines = [
        Line(number, [Cell(t, (50, 100 + 20 * i, 300, 108 + 20 * i))], "pdfplumber-text")
        for i, t in enumerate(texts)
    ]
    return PageInfo(number, 595, 842, "pdfplumber-text", lines)


def test_only_the_pages_with_a_fee_are_worth_the_model() -> None:
    """SYNTHETIC: a page with a fee found or a cost named beside a figure, or any of a price list."""
    pages = [
        _printed(1, "Alpha Fund 100 12.50 1,250.00"),
        _printed(2, "Custody fee 25.00"),
        _printed(3, "Fees are described in the brochure"),
        _printed(4, "Alpha 0.80"),
    ]
    fact = _fact("0.80", [50, 100, 300, 108], "Alpha", "rate_pct")
    fact.evidence.page = 4
    assert tablemodel.fee_pages(pages, [fact], price_list=False) == [2, 4]
    assert tablemodel.fee_pages(pages, [], price_list=True) == [1, 2, 3, 4]


def test_the_model_reads_the_wanted_pages_under_their_own_numbers(tmp_path, monkeypatch) -> None:
    """SYNTHETIC: a five page file; the model sees pages 2 and 5 alone, and the stored grids say so."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    for n in range(1, 6):  # long enough to count as a page with a text layer
        c.drawString(50, 700, f"SYNTHETIC page {n}")
        c.drawString(50, 600, "Text of a statement page without any figure. " * 2)
        c.showPage()
    c.save()
    runs = []

    def run(data: bytes) -> dict:
        texts = [p.lines[0].text for p in read_pdf(data)]
        runs.append(texts)
        return {
            "pages": {
                str(i): {"tables": [], "texts": [{"kind": "title", "text": t, "bbox": [0, 0, 1, 1]}]}
                for i, t in enumerate(texts, 1)
            }
        }

    monkeypatch.setenv("PCE_TABLE_MODEL", "on")
    monkeypatch.setenv("PCE_TABLE_MODEL_CACHE", str(tmp_path))
    monkeypatch.setattr(tablemodel, "available", lambda: True)
    monkeypatch.setattr(tablemodel, "_run", run)
    data = buf.getvalue()

    def titles(wanted: list[int]) -> dict[int, str]:
        return {n: g.texts[0].text for n, g in tablemodel.grids(data, wanted).items()}

    assert titles([2, 5]) == {2: "SYNTHETIC page 2", 5: "SYNTHETIC page 5"}
    assert titles([5]) == {5: "SYNTHETIC page 5"}  # from the store
    assert titles([1, 5]) == {1: "SYNTHETIC page 1", 5: "SYNTHETIC page 5"}  # page 1 was not stored
    assert len(runs) == 2
    assert tablemodel.grids(data, []) == {}


def test_a_kid_is_read_without_the_model(monkeypatch) -> None:
    """SYNTHETIC: the same page asks the model for its grids as a price list, and for none as a KID."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.drawString(50, 700, "SYNTHETIC page of costs, long enough to count as a text layer of its own")
    c.drawString(50, 650, "Management fees and other administrative costs 1.25%")
    c.save()
    asked: list[list[int]] = []
    monkeypatch.setattr(tablemodel, "grids", lambda _data, wanted: asked.append(wanted) or {})
    for doc_type in (DocType.TARIFF, DocType.KID):
        extract("SYNTHETIC.pdf", buf.getvalue(), doc_type)
    assert asked == [[1], []]
