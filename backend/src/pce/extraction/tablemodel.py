"""Table grids from a local table-structure model, as a second source of context for a figure's label.

Docling (MIT) finds the tables on the rendered page with its layout model heron (RT-DETRv2; code and
weights Apache-2.0, ``docling-project/docling-layout-heron``) and reads each table's grid with TableFormer
(code ``docling-ibm-models``, MIT; weights ``docling-project/docling-models``, whose model card says
CDLA-Permissive-2.0: permissive, but not MIT/Apache/BSD, so shipping the weights needs a recorded licence
decision): rows, columns, spanning cells, which cells are column headers, row headers and section rows.
The cells are matched to the words of the PDF text layer, so every cell has its printed text and its box
in PDF points (top-left origin).

The finder labels a figure from geometry; on layouts it was not written for it misses the upper level of
a two-level column header, the section row, or the title over the table. ``enrich`` looks a fact's value
box up in the grid and ADDS the header words the label lacks. It never changes a value, never adds a fact
and never removes a word: a fact whose box is in no grid cell is left as it is.

Optional. ``PCE_TABLE_MODEL``:

- unset / ``auto`` (SC-5.50): on when Docling is installed, ``PCE_TABLE_MODEL_DIR`` holds the weights and
  the process may use at least ``MIN_MEMORY_MB`` (the Docker image sets this up; a laptop checkout without
  the weights, or a 512 MB host, reads exactly as before);
- ``off``: nothing runs (the app works without Docling and without the weights);
- ``on``: run the model on the document (needs ``uv sync --extra docling`` and the weights on disk; about
  10-60 s per page with tables on 4 CPU cores, so it is for batch reading, not for an interactive upload);
- ``cache``: only use grids already stored in ``PCE_TABLE_MODEL_CACHE`` (benchmarks).

Grids are stored per document hash under ``PCE_TABLE_MODEL_CACHE`` when it is set. Nothing leaves the
machine: ``HF_HUB_OFFLINE`` is forced before the model loads, so missing weights mean no grid, never a
download at run time (fetch them once with ``docling-tools models download``).
"""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2 as pdfium

from .layout import PageInfo, open_pdfium
from .models import Evidence, Fact, Review
from .numbers import find_numbers
from .regions import _memory_limit_mb

MODEL = "docling-tableformer-accurate"
MIN_MEMORY_MB = 4000  # measured 19 Dec: a 25-table document peaks at ~2.8 GB
MAX_PAGES = 40  # with more pages to read the model is skipped: its seconds per page add up
_CONVERTER = None
_LOCK = threading.Lock()

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class GridCell:
    text: str
    bbox: Box | None
    r0: int
    r1: int  # exclusive
    c0: int
    c1: int  # exclusive
    kind: str = ""  # "col_header" | "row_header" | "row_section" | ""


@dataclass(frozen=True)
class Grid:
    bbox: Box
    rows: int
    cols: int
    cells: tuple[GridCell, ...]


@dataclass(frozen=True)
class Text:
    kind: str  # docling label: section_header | title | caption | text | ...
    text: str
    bbox: Box


@dataclass
class PageGrids:
    tables: list[Grid] = field(default_factory=list)
    texts: list[Text] = field(default_factory=list)


def mode() -> str:
    how = os.environ.get("PCE_TABLE_MODEL", "auto").lower()
    return ("on" if _auto_ok() else "off") if how == "auto" else how


def _auto_ok() -> bool:
    weights = os.environ.get("PCE_TABLE_MODEL_DIR")
    limit = _memory_limit_mb()
    return (
        bool(weights)
        and Path(weights).is_dir()
        and (limit is None or limit >= MIN_MEMORY_MB)
        and importlib.util.find_spec("docling") is not None
    )


def available() -> bool:
    """The model can run here: switched on and Docling installed."""
    return mode() == "on" and importlib.util.find_spec("docling") is not None


def _cache_path(data: bytes) -> Path | None:
    root = os.environ.get("PCE_TABLE_MODEL_CACHE")
    return Path(root) / f"{hashlib.sha256(data).hexdigest()}.json" if root else None


def _converter():
    global _CONVERTER
    with _LOCK:
        if _CONVERTER is None:
            os.environ["HF_HUB_OFFLINE"] = "1"  # weights are on disk or the model does not run
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions, TableFormerMode
            from docling.document_converter import DocumentConverter, PdfFormatOption

            opts = PdfPipelineOptions()
            if os.environ.get("PCE_TABLE_MODEL_DIR"):
                opts.artifacts_path = os.environ["PCE_TABLE_MODEL_DIR"]
            opts.do_ocr = False  # the app has its own readers; cells take the text layer's words
            opts.do_table_structure = True
            opts.table_structure_options.mode = TableFormerMode.ACCURATE
            opts.table_structure_options.do_cell_matching = True
            _CONVERTER = DocumentConverter(
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)}
            )
        return _CONVERTER


def _run(data: bytes) -> dict:
    """Docling on one PDF -> the stored form: {"pages": {"1": {"tables": [...], "texts": [...]}}}."""
    from docling.datamodel.base_models import DocumentStream

    t0 = time.perf_counter()
    doc = _converter().convert(DocumentStream(name="document.pdf", stream=io.BytesIO(data))).document
    pages: dict[str, dict] = {}

    def box(b, page_no: int) -> list[float]:
        b = b.to_top_left_origin(doc.pages[page_no].size.height)
        return [round(b.l, 2), round(b.t, 2), round(b.r, 2), round(b.b, 2)]

    for t in doc.tables:
        if not t.prov:
            continue  # no box, no trust
        no = t.prov[0].page_no
        cells = [
            {
                "text": c.text,
                "bbox": box(c.bbox, no) if c.bbox else None,
                "r0": c.start_row_offset_idx,
                "r1": c.end_row_offset_idx,
                "c0": c.start_col_offset_idx,
                "c1": c.end_col_offset_idx,
                "kind": "col_header"
                if c.column_header
                else ("row_header" if c.row_header else ("row_section" if c.row_section else "")),
            }
            for c in t.data.table_cells
        ]
        pages.setdefault(str(no), {"tables": [], "texts": []})["tables"].append(
            {
                "bbox": box(t.prov[0].bbox, no),
                "rows": t.data.num_rows,
                "cols": t.data.num_cols,
                "cells": cells,
            }
        )
    for x in doc.texts:
        if x.prov and x.text.strip():
            no = x.prov[0].page_no
            pages.setdefault(str(no), {"tables": [], "texts": []})["texts"].append(
                {
                    "kind": str(getattr(x.label, "value", x.label)),
                    "text": x.text,
                    "bbox": box(x.prov[0].bbox, no),
                }
            )
    return {"model": MODEL, "seconds": round(time.perf_counter() - t0, 2), "pages": pages}


def _load(stored: dict) -> dict[int, PageGrids]:
    out: dict[int, PageGrids] = {}
    for no, pg in stored.get("pages", {}).items():
        out[int(no)] = PageGrids(
            [
                Grid(
                    tuple(t["bbox"]),
                    t["rows"],
                    t["cols"],
                    tuple(
                        GridCell(
                            c["text"],
                            tuple(c["bbox"]) if c["bbox"] else None,
                            c["r0"],
                            c["r1"],
                            c["c0"],
                            c["c1"],
                            c["kind"],
                        )
                        for c in t["cells"]
                    ),
                )
                for t in pg["tables"]
            ],
            [Text(x["kind"], x["text"], tuple(x["bbox"])) for x in pg["texts"]],
        )
    return out


def fee_pages(pages: list[PageInfo], facts: list[Fact], price_list: bool) -> list[int]:
    """The pages worth the model's seconds: every page of a price list, elsewhere those with a fee already
    found or a line that names a cost beside a figure. The grid only names fees, and most pages of a long
    statement have none."""
    if price_list:
        return [p.number for p in pages]
    from .verify import COST_NAME  # verify reads the finder, which this module only needs when it runs

    found = {f.evidence.page for f in facts if f.kind in FEE_KINDS}
    return [
        p.number
        for p in pages
        if p.number in found or any(COST_NAME.search(ln.text) and re.search(r"\d", ln.text) for ln in p.lines)
    ]


def _only(data: bytes, wanted: list[int]) -> bytes:
    """The PDF with the wanted pages alone."""
    with open_pdfium(data) as whole, pdfium.PdfDocument.new() as part:
        part.import_pages(whole, [n - 1 for n in wanted])
        out = io.BytesIO()
        part.save(out)
    return out.getvalue()


def grids(data: bytes, wanted: list[int]) -> dict[int, PageGrids]:
    """Table grids of the wanted pages of a PDF by 1-based page number; empty when the model is off, missing
    or fails."""
    how = mode()
    if how not in ("on", "cache") or not wanted:
        return {}
    path = _cache_path(data)
    if path is not None and path.is_file():
        stored = json.loads(path.read_text(encoding="utf-8"))
        if how == "cache" or set(wanted) <= set(stored.get("read", wanted)):  # no "read": the whole file
            return {n: g for n, g in _load(stored).items() if n in wanted}
    if not available() or len(wanted) > MAX_PAGES:
        return {}
    try:
        stored = _run(_only(data, wanted))
    except Exception:  # weights missing, a PDF docling cannot parse: geometry alone
        return {}
    stored["pages"] = {str(wanted[int(n) - 1]): page for n, page in stored["pages"].items()}
    stored["read"] = wanted
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(stored), encoding="utf-8")
    return _load(stored)


# ---------- context of a figure: pure functions over a grid (no model needed) ----------

HEADINGS = ("section_header", "title", "caption")
# facts whose label says what a cost is; a position or a document total keeps its label
FEE_KINDS = frozenset({"fee_observed", "fee_rule", "product_cost", "cash_debit", "reported", "fee_mention"})
_WORD = re.compile(r"[a-zà-ÿ]{3,}")
_CURRENCY = re.compile(r"(?<![A-Za-z])(CHF|EUR|USD|GBP|JPY|CAD|AUD|SEK|NOK|DKK)(?![A-Za-z])|([€$£])")
_SYMBOLS = {"€": "EUR", "$": "USD", "£": "GBP"}
_PART = 140  # characters of one header kept in a label


@dataclass(frozen=True)
class Context:
    """What the grid says about one figure, outermost first in every path."""

    title: str = ""  # heading printed over the table
    section: str = ""  # the section row above the figure's row ("LINEA VALUE")
    rows: tuple[str, ...] = ()  # row header cells, left to right
    columns: tuple[str, ...] = ()  # column header cells over the figure, top to bottom
    unit: str = ""  # a cell of the row that prints only a unit or currency ("%", "€", "CHF")
    stub: tuple[str, ...] = ()  # column header cells over the row headers: what the rows are
    own: str = ""  # the whole text of the figure's cell, when the step reads it

    @property
    def parts(self) -> tuple[str, ...]:
        return tuple(x for x in (self.title, self.section, *self.stub, *self.rows, *self.columns) if x)


def _words(s: str) -> set[str]:
    return set(_WORD.findall(s.lower()))


def _inside(b: Box, x: float, y: float, pad: float = 1.0) -> bool:
    return b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad


def _is_unit(text: str) -> bool:
    t = text.strip()
    return bool(t) and len(t) <= 4 and (t in ("%", "‰", "bp", "bps") or bool(_CURRENCY.fullmatch(t)))


def _is_text(c: GridCell) -> bool:
    """A cell that names something: words, and not a printed figure with its unit."""
    return bool(_words(c.text)) and not _is_unit(c.text) and not re.match(r"^[\s(+-]*\d", c.text)


def _row_cells(grid: Grid, r: int, before: int) -> list[GridCell]:
    return sorted(
        (
            c
            for c in grid.cells
            if c.r0 <= r < c.r1 and c.c1 <= before and c.kind not in ("col_header", "row_section")
        ),
        key=lambda c: c.c0,
    )


def _priced(text: str) -> bool:
    return any(n.priced for n in find_numbers(text))


def _unmarked_header_rows(grid: Grid) -> int:
    """1 when the model marked no column header and the first row is one: it prints no price or rate and
    the rows under it do ("€ / unit | 1 - 10 units | 11 - 25 units" over "Coin | 25 EUR | 20 EUR")."""
    if any(c.kind == "col_header" for c in grid.cells):
        return 0
    first = [c for c in grid.cells if c.r0 == 0 and c.r1 == 1]
    under = [c for c in grid.cells if c.r0 >= 1 and c.c0 >= 1]
    if (
        grid.rows >= 2
        and grid.cols >= 3
        and len(first) == grid.cols
        and all(c.text.strip() and not _priced(c.text) for c in first)
        and sum(1 for c in under if _priced(c.text)) * 2 >= len(under) > 0
    ):
        return 1
    return 0


def context(page: PageGrids, bbox: Box | list[float]) -> Context | None:
    """Header paths of the figure printed at ``bbox``, or None when it is in no body cell of a grid."""
    x, y = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    for grid in page.tables:
        cell = next((c for c in grid.cells if c.bbox and _inside(c.bbox, x, y)), None)
        if cell is None:
            continue
        if cell.kind in ("col_header", "row_section"):
            return None  # a number in a header is a band limit or a year, not a figure under a header
        top = _unmarked_header_rows(grid)
        if cell.r0 < top:
            return None
        heads = sorted(
            (
                c
                for c in grid.cells
                if (c.kind == "col_header" or c.r1 <= top)
                and c.c0 < cell.c1
                and cell.c0 < c.c1
                and c.r1 <= cell.r0
            ),
            key=lambda c: (c.r0, c.c0),
        )
        columns: list[str] = []
        for c in heads:
            text = " ".join(c.text.split())
            if text and text not in columns:
                columns.append(text)
        left = _row_cells(grid, cell.r0, cell.c0)
        # the first column is the row header also where it prints a band limit ("€ 100.000 | € 50,00")
        named = [c for c in left if _is_text(c) or (c.c0 == 0 and c.text.strip() and not _is_unit(c.text))]
        rows = [" ".join(c.text.split()) for c in named]
        # the header over the row-header column says what the rows are ("Portfolio value at quarter end")
        stub: list[str] = []
        for c in grid.cells:
            text = " ".join(c.text.split())
            if (
                (c.kind == "col_header" or c.r1 <= top)
                and c.r1 <= cell.r0
                and any(c.c0 < n.c1 and n.c0 < c.c1 for n in named)
                and not (c.c0 < cell.c1 and cell.c0 < c.c1)  # a title across the table is a column header
                and text
                and text not in stub
            ):
                stub.append(text)
        if not rows and cell.bbox:
            # the row label is printed once between two lines of figures ("Monetaria" beside a "%" line
            # and a "€" line): the model files it under one of them; the other line takes the nearest
            h = cell.bbox[3] - cell.bbox[1]
            near = [
                c
                for r in (cell.r0 - 1, cell.r0 + 1)
                if 0 <= r < grid.rows
                for c in _row_cells(grid, r, cell.c0)
                if _is_text(c) and c.bbox and c.r1 - c.r0 == 1
            ]
            near = [c for c in near if abs((c.bbox[1] + c.bbox[3]) / 2 - y) <= 1.5 * h]
            if near:
                best = min(near, key=lambda c: abs((c.bbox[1] + c.bbox[3]) / 2 - y))
                rows = [" ".join(best.text.split())]
        unit = next((c.text.strip() for c in left if _is_unit(c.text)), "")
        if not unit and columns and columns[-1] == "%":
            unit = "%"  # "USD | %" under each title: the lowest column header is the bare unit
        section = next(
            (
                " ".join(c.text.split())
                for c in sorted(grid.cells, key=lambda c: -c.r0)
                if c.kind == "row_section" and c.r1 <= cell.r0 and c.text.strip()
            ),
            "",
        )
        above = [
            t
            for t in page.texts
            if t.kind in HEADINGS
            and t.bbox[3] <= grid.bbox[1] + 2
            and t.bbox[0] < grid.bbox[2]
            and grid.bbox[0] < t.bbox[2]
        ]
        # the heading right over the table, not one that heads another table further up
        tops = [g.bbox[3] for g in page.tables if g.bbox[3] <= grid.bbox[1]]
        above = [t for t in above if not tops or t.bbox[1] >= max(tops) - 2]
        title = " ".join(max(above, key=lambda t: t.bbox[3]).text.split()) if above else ""
        return Context(title, section, tuple(rows), tuple(columns), unit, tuple(stub))
    return None


# a rate with a floor in one cell ("0,3% wartości ..., nie mniej niż 50,00 zł") is a tariff in any language
_FLOOR = re.compile(
    r"nie mniej niż|not less than|at least|mindestens|\bmind?\.|minimum|minimo|m[íi]nim|au moins|almeno|"
    r"minimaln|minimáln|ne méně než|min[ds]t",
    re.I,
)


def _rate_with_floor(own: str) -> bool:
    nums = find_numbers(own)
    return any(n.is_rate for n in nums) and any(n.currency for n in nums) and bool(_FLOOR.search(own))


def enrich(
    facts: list[Fact],
    pages: dict[int, PageGrids],
    kinds: frozenset[str] = FEE_KINDS,
    lookup: Callable[..., Context | None] | None = None,
) -> int:
    """Add to each fact's label the header words its grid cell has and the label lacks.

    The rule's label is kept whole; missing title / section / row headers go in front, missing column
    headers behind. A currency printed in the row's unit cell or in the column header is attached to an
    amount that has none. Returns how many labels changed.
    """
    changed = 0
    for f in facts:
        ev = f.evidence
        if ev.page not in pages or not ev.bbox or f.value is None or f.kind not in kinds:
            continue
        ctx = (lookup or context)(pages[ev.page], ev.bbox)
        if ctx is None:
            continue
        have = _words(f"{f.label} {ev.snippet}")
        front, back = [], []
        for part, where in (
            (ctx.title, front),
            (ctx.section, front),
            *((r, front) for r in ctx.stub),
            *((r, front) for r in ctx.rows),
            *((c, back) for c in ctx.columns),
        ):
            new = _words(part) - have
            if new:
                where.append(part[:_PART])
                have |= new
        f.extra["ruled_table" if lookup else "table_model"] = {
            "title": ctx.title[:_PART],
            "section": ctx.section[:_PART],
            "stub": [r[:_PART] for r in ctx.stub],
            "rows": [r[:_PART] for r in ctx.rows],
            "columns": [c[:_PART] for c in ctx.columns],
            "unit": ctx.unit,
        }
        if front or back:
            f.extra.setdefault("label_rule", f.label)
            f.label = " › ".join([*front, f.label])
            if back:
                f.label = f"{f.label} | {' | '.join(back)}"
            changed += 1
        bare = f.field == "amount" and f.currency is None and not f.extra.get("unit")
        if bare and ctx.unit == "%":
            # "% | 0,15 | 0,40" over "€ | 1.500 | 4.000": the unit is printed once, in a cell of the row
            f.field = "rate_pct"
            f.extra["unit"] = "%"
        elif bare:
            f.currency = _currency(ctx)
    return changed


def _currency(ctx: Context) -> str | None:
    m = _CURRENCY.search(ctx.unit) or next(
        (m for c in reversed(ctx.columns) if (m := _CURRENCY.search(c))), None
    )
    return (m.group(1) or _SYMBOLS[m.group(2)]) if m else None


def locate(
    pages: list[PageInfo],
    grids: dict[int, PageGrids],
    facts: list[Fact],
    price_list: bool = False,
    lookup: Callable[..., Context | None] | None = None,
    source: str = "table_model",
) -> list[Fact]:
    """Figures in a grid cell that the rules did not report, where the grid's headers name a fee.

    The number is one the reader printed on the page (same number reading as the finder); only its
    context comes from the model. The model alone is not trusted: every such fact is ``needs_review``
    (reason ``table_model_only``), so it is shown to the analyst and never enters a total by itself.
    ``price_list``: the document is a price schedule, where a priced cell of a grid needs no fee word.
    """
    from . import finder  # the finder's number reading and vocabulary; it does not import this module

    out: list[Fact] = []
    for page in pages:
        pg = grids.get(page.number)
        if pg is None or not pg.tables:
            continue
        taken = [f.evidence.bbox for f in facts if f.evidence.page == page.number and f.evidence.bbox]
        for ln in page.lines:
            for v in finder._values(ln):
                x, y = (v.bbox[0] + v.bbox[2]) / 2, (v.bbox[1] + v.bbox[3]) / 2
                if any(_inside(tuple(b), x, y) for b in taken):
                    continue
                ctx = (lookup or context)(pg, v.bbox)
                if ctx is None or not ctx.rows:
                    continue  # a figure needs a row label of its own
                unit = v.num.unit or ("%" if ctx.unit == "%" else "")
                currency = v.num.currency or (None if unit else _currency(ctx))
                if v.weak and not unit and not currency and not v.num.priced:
                    continue  # a bare integer with no unit in its row or header is not a price
                row = " ".join(ctx.rows)
                heads = " ".join(x for x in (ctx.title, ctx.section) if x)
                # in a price list a cell that prints its own currency or percent beside a row header is
                # a price whatever the service is called ("Coin | 25 EUR"), with or without a header row
                priced = price_list and v.num.priced
                named = finder.FEE_WORDS.search(" ".join(ctx.parts)) or priced or _rate_with_floor(ctx.own)
                vetoed = finder.NOT_FEE.search(row) or (
                    not finder.FEE_WORDS.search(row)
                    and (
                        finder.NOT_FEE.search(ctx.columns[-1] if ctx.columns else "")
                        or finder.SCENARIO.search(heads)
                    )
                )
                base = (
                    abs(v.num.value) >= finder.THRESHOLD
                    and unit != "%"
                    and finder.INVESTED.search(row)
                    and not finder.FEE_WORDS.search(row)
                )
                if not named or vetoed or base:
                    continue
                label = " › ".join(x[:_PART] for x in (ctx.title, ctx.section, *ctx.stub, *ctx.rows) if x)
                if ctx.columns:
                    label = f"{label} | {' | '.join(c[:_PART] for c in ctx.columns)}"
                taken.append(list(v.bbox))
                field_name, stated = finder.rate_or_amount(unit, v.num.value)
                out.append(
                    Fact(
                        key=f"p{page.number}:{source}:{v.num.text}:{round(v.bbox[0])}:{round(v.bbox[1])}",
                        kind="fee_mention",
                        field=field_name,
                        label=label,
                        value=stated,
                        currency=currency,
                        measurement="observed_in_document",
                        extra={"printed": v.num.text, "unit": unit, "label_source": source},
                        evidence=Evidence(
                            page=page.number,
                            bbox=[round(b, 2) for b in v.bbox],
                            page_width=page.width,
                            page_height=page.height,
                            snippet=ln.text[:300],
                            engine=ln.engine,
                            confidence=ln.confidence,
                            region="table",
                        ),
                        review=Review(status="needs_review", reasons=[f"{source}_only"]),
                    )
                )
    return out
