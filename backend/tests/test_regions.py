"""Vision regions feed the structure tree (SC-5.40). All pages are SYNTHETIC, drawn with reportlab.

The model itself runs only where onnxruntime and its weights are installed; the wiring is tested with
boxes given by hand, so the suite needs neither.
"""

from __future__ import annotations

import io

import pytest
from reportlab.pdfgen import canvas

from pce.extraction import regions
from pce.extraction.layout import read_pdf
from pce.extraction.regions import Region
from pce.extraction.structure import build

W, H = 595, 842


def _pdf() -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setFont("Helvetica", 8)
    c.drawString(50, H - 30, "SYNTHETIC Example Bank AG")
    c.setFont("Helvetica-Bold", 14)
    c.drawString(50, 760, "Services and conditions")
    c.setFont("Helvetica", 10)
    c.drawString(50, 735, "The conditions below apply to every account held with the bank.")
    # a text grid: no figure column, so geometry alone does not call it a table
    rows = [
        ("Service", "Condition"),
        ("Safekeeping", "on request"),
        ("Statements", "quarterly"),
        ("Transfers", "free"),
    ]
    for k, (a, b) in enumerate(rows):
        c.setFont("Helvetica-Bold" if k == 0 else "Helvetica", 10)
        c.drawString(60, 700 - 16 * k, a)
        c.drawString(260, 700 - 16 * k, b)
    c.showPage()
    c.save()
    return buf.getvalue()


def _boxes() -> dict[int, list[Region]]:
    return {
        1: [
            Region("page_header", (45, 20, 200, 36), 0.9),
            Region("section_header", (45, 70, 260, 88), 0.9),
            Region("text", (45, 98, 400, 112), 0.9),
            Region("table", (55, 130, 330, 200), 0.9),
        ]
    }


def _line(pages, text: str) -> int:
    return next(i for i, ln in enumerate(pages[0].lines) if ln.text.startswith(text))


def test_model_boxes_make_heads_headings_and_text_tables() -> None:
    pages = read_pdf(_pdf())
    ds = build(pages, _boxes())
    assert ds.info(1, _line(pages, "SYNTHETIC")).region == "header"
    assert ds.section_path(1, _line(pages, "The conditions")) == ["Services and conditions"]
    safekeeping = _line(pages, "Safekeeping")
    assert ds.info(1, safekeeping).table is not None
    assert ds.column_header(1, safekeeping, 1) == "Condition"


def test_without_the_model_geometry_alone_decides() -> None:
    pages = read_pdf(_pdf())
    plain, none = build(pages), build(pages, None)
    assert plain.lines == none.lines and plain.tables == none.tables
    assert (
        plain.info(1, _line(pages, "Safekeeping")).table is None
    )  # text grid: geometry needs a figure column


def test_model_can_be_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PCE_LAYOUT_MODEL", "off")
    assert regions.available() is False


@pytest.mark.skipif(not regions.available(), reason="vision model not installed")
def test_model_finds_the_table_on_a_drawn_page() -> None:
    found = regions.detect_pdf(_pdf())
    kinds = {r.kind for r in found[1]}
    assert "table" in kinds


def test_small_memory_box_keeps_geometry_only(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(regions, "_memory_limit_mb", lambda: 512)
    assert regions.available() is False
