"""Tables drawn with ruling lines: the cells as printed, as context for the figures in them (SC-5.55).

Many price books and cost sheets draw every cell border. Text lines lose that: a header wrapped over four
lines ("Korte / obli- / gatio- / ner") or a row label centred beside three lines of figures belongs to a
cell, not to a line. pdfplumber (MIT) rebuilds the cells from the page's own rules, so no model is needed
and nothing is guessed: a table without rules gives no context here.

``context`` answers for one figure: the title over the table, the section row, the row labels left of it,
the column headers above it and the unit printed in a cell of its own. It returns the table model's
``Context``, so ``tablemodel.enrich`` and ``tablemodel.locate`` use it unchanged: words are added to a label,
never removed, and a figure found only here is always for a person to confirm.

A table that continues from the page before without repeating its header takes the header of that table
when both have the same column borders.
"""

from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass, field
from itertools import pairwise

import pdfplumber

from .layout import Line, PageInfo
from .numbers import find_numbers
from .tablemodel import Box, Context, _is_unit, _priced, _words

log = logging.getLogger(__name__)

MAX_CELL_CHARS = 400  # a longer "cell" is a frame drawn around text, not a table cell
MAX_FIGURES_ON_LINE = 2  # three figures on one line of one cell: rows the table does not rule apart
_NO_VALUE = re.compile(r"^(?:[-–—x×]|n/?a|nie dotyczy)$", re.I)
_BAND = re.compile(r"\d\s*[-–]\s*(?:\d|$)|^\s*[<>≥≤]")  # "500.000 - 1.499.999", "> 1.500.000"
_KRONE = re.compile(r"kr\.?", re.I)
_SUB_ROW = re.compile(r"^\s*[-–•+]\s*\w")


def _joined(lines: list[str]) -> str:
    """Printed lines as one text; a word split at a line end is whole again ("obli- / gationer")."""
    out = ""
    for t in lines:
        split = re.search(r"[^\W\d_]{2}-$", out) and t[:1].islower()
        out = f"{out[:-1]}{t}" if split else f"{out} {t}".strip()
    return out


@dataclass
class Cell:
    bbox: Box
    lines: list[tuple[float, str]]  # vertical centre and text of each printed line

    @property
    def text(self) -> str:
        return _joined([t for _, t in self.lines])

    @property
    def is_figure(self) -> bool:
        """The cell prints a price or a decimal number, or says that there is none."""
        t = self.text
        if _NO_VALUE.match(t.strip()):
            return True
        return bool(re.match(r"^\W*(?:[A-Za-z]{1,3}\.?\s?)?\d", t)) and (
            _priced(t)
            or (not _BAND.search(t) and bool(re.fullmatch(r"[\d\s.,'’*-]*[.,]\d+[\d\s.,'’*-]*", t)))
        )


@dataclass
class Table:
    bbox: Box
    cells: list[Cell]
    title: str = ""
    carried: list[Cell] = field(default_factory=list)  # header cells of the same table one page before

    @property
    def edges(self) -> list[float]:
        return sorted({round(x) for c in self.cells for x in (c.bbox[0], c.bbox[2])})

    @property
    def header(self) -> list[Cell]:
        """The cells above the first row that prints a figure, or the ones carried from the page before."""
        first = min((c.bbox[1] for c in self.cells if c.is_figure), default=None)
        if first is None:
            return []
        return [c for c in self.cells if c.text and c.bbox[3] <= first + 1] or self.carried


@dataclass
class RuledPage:
    tables: list[Table] = field(default_factory=list)


def _page_words(lines: list[Line]) -> list[tuple[Box, str]]:
    """The words the app read on the page, each with its box (raised footnote marks already removed)."""
    out: list[tuple[Box, str]] = []
    for c in (c for ln in lines for c in ln.cells):
        words = c.words or [(0, c.bbox)]
        ends = [*(o for o, _ in words[1:]), len(c.text)]
        out += [(tuple(b), c.text[o:e].strip()) for (o, b), e in zip(words, ends, strict=True)]
    return out


def _cells(boxes: list[Box], words: list[tuple[Box, str]]) -> list[Cell]:
    """The words of each box, as printed lines. Smaller boxes first: a word belongs to one cell only."""
    out: dict[Box, list[tuple[float, float, str]]] = {b: [] for b in boxes}
    order = sorted(boxes, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
    for wb, text in words:
        x, y = (wb[0] + wb[2]) / 2, (wb[1] + wb[3]) / 2
        box = next((b for b in order if b[0] <= x <= b[2] and b[1] <= y <= b[3]), None)
        if box is not None:
            out[box].append((y, wb[0], text))
    cells = []
    for b, ws in out.items():
        rows: list[list[tuple[float, float, str]]] = []
        for w in sorted(ws):
            if rows and w[0] - rows[-1][0][0] <= 3:
                rows[-1].append(w)
            else:
                rows.append([w])
        cells.append(
            Cell(b, [(r[0][0], " ".join(t for _, _, t in sorted(r, key=lambda w: w[1]))) for r in rows])
        )
    return cells


def _title(page: PageInfo, table: Box, above: float) -> str:
    """The nearest line of words over the table and under the table before it."""
    near = [
        ln
        for ln in page.lines
        if above - 2 <= ln.bbox[1]
        and ln.bbox[3] <= table[1] + 2
        and table[1] - ln.bbox[3] <= 45
        and ln.bbox[0] < table[2]
        and table[0] < ln.bbox[2]
        and _words(ln.text)
        and len(ln.text) <= 140
    ]
    return max(near, key=lambda ln: ln.bbox[3]).text if near else ""


def read(data: bytes, pages: list[PageInfo]) -> dict[int, RuledPage]:
    """Ruled tables by page number, text-layer pages only. A page that cannot be read gives none."""
    out: dict[int, RuledPage] = {}
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for info in pages:
            if info.engine != "pdfplumber-text":
                continue
            page = pdf.pages[info.number - 1]
            try:
                found = [t for t in page.find_tables() if len(t.cells) >= 4]
            except Exception:  # pdfminer raises several types on odd drawings: read the page without tables
                log.warning("ruled tables not read on page %d", info.number, exc_info=True)
                continue
            tables: list[Table] = []
            words = _page_words(info.lines) if found else []
            for t in sorted(found, key=lambda t: t.bbox[1]):
                above = max((u.bbox[3] for u in tables if u.bbox[3] <= t.bbox[1] + 1), default=0.0)
                tables.append(Table(t.bbox, _cells(t.cells, words), _title(info, t.bbox, above)))
            before = out.get(info.number - 1)
            if tables and before:
                last, first = before.tables[-1], tables[0]
                # a shaded header adds borders of its own: the page after repeats the column borders only
                same = len(first.edges) >= 4 and all(
                    any(abs(e - x) <= 3 for x in last.edges) for e in first.edges
                )
                if same and not first.header:
                    first.carried = last.header
            if tables:
                out[info.number] = RuledPage(tables)
    return out


def _row_label(cell: Cell, y: float, stacked: bool) -> str:
    """The label a figure at height ``y`` takes from a cell left of it. Beside a stack of figures each line
    of the label is a row of its own: the first line of its block, the last full line and the one at ``y``."""
    if not stacked or len(cell.lines) < 2:
        return cell.text
    ys = [ln[0] for ln in cell.lines]
    at = min(range(len(ys)), key=lambda k: abs(ys[k] - y))
    if abs(ys[at] - y) > 4:
        return cell.text
    step = min(b - a for a, b in pairwise(ys))
    top = at
    while top and ys[top] - ys[top - 1] <= 1.5 * step:
        top -= 1
    parent = next((k for k in range(at, top - 1, -1) if not _SUB_ROW.match(cell.lines[k][1])), top)
    return _joined([cell.lines[k][1] for k in sorted({top, parent, at})])


def _headers(table: Table, cell: Cell, label: Cell | None) -> tuple[list[str], str]:
    """(column headers over the cell, outermost first; the section row over it)."""
    x = (cell.bbox[0] + cell.bbox[2]) / 2
    width = table.bbox[2] - table.bbox[0]
    above = [c for c in table.cells if c.bbox[3] <= cell.bbox[1] + 1]
    column = [c for c in above if c.bbox[0] <= x <= c.bbox[2] and c.text]
    heads: list[Cell] = []
    section = ""
    for c in sorted(column, key=lambda c: -c.bbox[3]):
        named = any(_words(h.text) and not _is_unit(h.text) for h in heads)
        if c.bbox[2] - c.bbox[0] >= 0.85 * width:
            section = section or (c.lines[-1][1] if len(c.lines) > 1 else c.text)
            if named:
                break
            continue
        if c.is_figure:
            if named or (heads and any(not _is_unit(h.text) for h in heads)):
                break
            continue
        if len(c.text) > MAX_CELL_CHARS:
            break
        if section and named:
            break
        # the row's label runs across this header row's own columns: another part of the table
        under = [
            h
            for h in above
            if label is not None
            and h.text
            and abs(h.bbox[1] - c.bbox[1]) <= 1
            and label.bbox[0] - 1 <= h.bbox[0]
            and h.bbox[2] <= label.bbox[2] + 1
        ]
        if len(under) >= 3:
            break
        heads.append(c)
    if not heads:
        heads = [c for c in table.carried if c.bbox[0] - 3 <= x <= c.bbox[2] + 3]
        heads.sort(key=lambda c: -c.bbox[3])
    return [" ".join(h.text.split()) for h in reversed(heads)], section


def context(page: RuledPage, bbox: Box | list[float]) -> Context | None:
    """What the ruled table says about the figure at ``bbox``; None outside a table and in a header cell."""
    x, y = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    for table in page.tables:
        inside = [c for c in table.cells if c.bbox[0] <= x <= c.bbox[2] and c.bbox[1] <= y <= c.bbox[3]]
        if not inside:
            continue
        cell = min(inside, key=lambda c: (c.bbox[2] - c.bbox[0]) * (c.bbox[3] - c.bbox[1]))
        if len(cell.text) > MAX_CELL_CHARS or any(
            len(find_numbers(t)) > MAX_FIGURES_ON_LINE for _, t in cell.lines
        ):
            return None
        row = sorted(
            (c for c in table.cells if c is not cell and c.bbox[1] <= y <= c.bbox[3] and c.text),
            key=lambda c: c.bbox[0],
        )
        left = [c for c in row if c.bbox[2] <= cell.bbox[0] + 1]
        if not left:
            return None  # the first column names rows; it holds no figure of the table
        stacked = sum(1 for _, t in cell.lines if re.match(r"^\W*\d", t)) >= 2
        labels = [
            c
            for k, c in enumerate(left)
            if len(c.text) <= MAX_CELL_CHARS
            and not all(_is_unit(t) or _KRONE.fullmatch(t) for _, t in c.lines)
            and (k == 0 or not c.is_figure)
        ]
        wordy = [c for c in labels if _words(c.text) and not c.is_figure]
        if not cell.is_figure and not _priced(cell.text):
            return None  # a band limit or a year in a text cell
        rows = tuple(_row_label(c, y, stacked) for c in labels)
        unit = ""
        for c in left:
            t = min(c.lines, key=lambda ln: abs(ln[0] - y))[1] if stacked else c.text
            if _is_unit(t):
                unit = t.strip()
        nums = find_numbers(cell.text)
        columns, section = _headers(table, cell, wordy[-1] if wordy else None)
        if not unit and ((len(nums) == 1 and nums[0].unit == "%") or (columns and columns[-1] == "%")):
            unit = "%"
        # the table's own title row, when another section row stands between it and the figure
        first = [c for c in table.cells if c.text and c.bbox[1] <= table.bbox[1] + 1 and not c.is_figure]
        caption = first[0].text if len(first) == 1 and len(first[0].text) <= MAX_CELL_CHARS else ""
        title = " ".join(x for x in (table.title, caption if caption != section else "") if x)
        return Context(title, section, rows, tuple(columns), unit, (), cell.text)
    return None
