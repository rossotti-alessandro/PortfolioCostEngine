"""The two optional context steps on one page: table-model grid first, then VLM headings. SYNTHETIC."""

from __future__ import annotations

from pce.extraction import tablemodel
from pce.extraction import vlm_context as vc
from pce.extraction.layout import Cell, Line, PageInfo
from pce.extraction.models import Evidence, Fact
from pce.extraction.tablemodel import Grid, GridCell, PageGrids, Text


def _line(y: float, *cells: tuple[float, str], size: float = 9.0) -> Line:
    """A text line; each word gets its own box, 5 pt per character (SYNTHETIC geometry)."""
    out = []
    for x, text in cells:
        words, off = [], 0
        for w in text.split(" "):
            words.append((off, (x + 5 * off, y, x + 5 * (off + len(w)), y + 9)))
            off += len(w) + 1
        out.append(Cell(text, (x, y, x + 5 * len(text), y + 9), words, size))
    return Line(1, out, "pdfplumber-text")


def _page() -> PageInfo:
    """SYNTHETIC price list: a section title, a block title, then a grid with one header row."""
    return PageInfo(
        1,
        600,
        800,
        "pdfplumber-text",
        [
            _line(100, (30, "SYNTHETIC securities services"), size=12.0),
            _line(120, (30, "Brokerage abroad")),
            _line(140, (200, "Online orders"), (400, "Phone orders")),
            _line(155, (30, "Austria"), (210, "0.30 %"), (410, "0.45 %")),
            _line(170, (30, "Belgium"), (210, "0.35 %"), (410, "0.50 %")),
        ],
    )


def _grids() -> dict[int, PageGrids]:
    """What the table model reads on that page: the grid and the block title right over it. It does not
    see the section title further up."""

    def cell(text: str, r: int, c: int, kind: str = "") -> GridCell:
        x = (30, 200, 400)[c]
        return GridCell(text, (x, 140 + 15 * r, x + 150, 149 + 15 * r), r, r + 1, c, c + 1, kind)

    cells = [
        cell("Online orders", 0, 1, "col_header"),
        cell("Phone orders", 0, 2, "col_header"),
        cell("Austria", 1, 0, "row_header"),
        cell("0.30 %", 1, 1),
        cell("0.45 %", 1, 2),
        cell("Belgium", 2, 0, "row_header"),
        cell("0.35 %", 2, 1),
        cell("0.50 %", 2, 2),
    ]
    grid = Grid((30, 140, 550, 180), 3, 3, tuple(cells))
    return {1: PageGrids([grid], [Text("section_header", "Brokerage abroad", (30, 120, 110, 129))])}


def _facts() -> list[Fact]:
    return [
        Fact(
            key=f"{label}:{value}",
            kind="fee_mention",
            field="rate_pct",
            label=label,
            value=value,
            evidence=Evidence(page=1, bbox=[x, y, x + 25, y + 9], snippet=label),
        )
        for value, x, y, label in (
            ("0.30", 210, 155, "Austria"),
            ("0.45", 410, 155, "Austria"),
            ("0.35", 210, 170, "Belgium"),
            ("0.50", 410, 170, "Belgium"),
        )
    ]


HEADINGS = """T | SYNTHETIC securities services > Brokerage abroad
C | Online orders
C | Phone orders
END"""


def test_vlm_heading_the_grid_already_gave_is_not_stacked_a_second_time() -> None:
    facts = _facts()
    values = [(f.value, f.field, f.currency) for f in facts]
    tablemodel.enrich(facts, _grids())
    assert facts[0].label == "Brokerage abroad › Austria | Online orders"
    vc.merge(facts, vc.parse(HEADINGS), _page())
    # the VLM step adds the section title the grid lacks; block title and column header stand once
    assert facts[0].label == "SYNTHETIC securities services › Brokerage abroad › Austria | Online orders"
    assert facts[3].label == "SYNTHETIC securities services › Brokerage abroad › Belgium | Phone orders"
    assert facts[0].extra["label_rule"] == "Austria"  # the rules' own label stays on record
    assert [(f.value, f.field, f.currency) for f in facts] == values  # no model changes a value


def test_vlm_step_alone_still_adds_every_heading() -> None:
    facts = _facts()
    vc.merge(facts, vc.parse(HEADINGS), _page())
    assert facts[1].label == "SYNTHETIC securities services › Brokerage abroad › Austria | Phone orders"
