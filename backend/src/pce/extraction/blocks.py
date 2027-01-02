"""Holdings printed over two or three close lines, as one line each (SC-5.94).

"FARM CREDIT BANKS | 101.12 | 455,048.10" / "3133ERMB4 | 450,000.00" / "FUNDING CORP 4.25": the white space
between two holdings is wider than between the lines of one. Every bank orders the lines in its own way, so
nothing here depends on the order: what stands above each other in one column is a name when it is text. Two
figures above each other are two columns, and so are their titles; the second one moves beside the page. The
rows are then read like any others, by their titles and their arithmetic."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from itertools import pairwise

from . import columns
from . import holdings as h
from .layout import Cell, Line, PageInfo

Box = tuple[float, float, float, float]

BLOCKS = 4  # holdings of the same shape before white space means anything
MOST_LINES = 5
WIDER = 1.5  # the space between two holdings against that between two lines of one
TITLE_LINES = 9  # lines above the first holding that may hold titles


def _figure(text: str) -> bool:
    return bool(h._NUMBER.match(text) or h._DATE_ONLY.match(text) or re.fullmatch(r"[-—–]+", text.strip()))


def _over(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2]


def _split(lines: Sequence[Line], wide: float) -> list[list[int]]:
    out: list[list[int]] = []
    for i, line in enumerate(lines):
        if out and line.bbox[1] - lines[i - 1].bbox[1] <= wide:
            out[-1].append(i)
        else:
            out.append([i])
    return out


def _columns(lines: Sequence[Line], block: Sequence[int]) -> tuple[list[list[Cell]], list[list[Cell]]]:
    """What stands above each other in a block: its texts and its figures, each from top to bottom."""
    groups: list[list[Cell]] = []
    for i in block:
        for cell in lines[i].cells:
            near = [g for g in groups if any(_over(cell.bbox, c.bbox) for c in g)]
            groups = [g for g in groups if not any(g is n for n in near)]
            groups.append([c for g in near for c in g] + [cell])
    texts = [g for g in groups if not all(_figure(c.text) for c in g)]
    return texts, [g for g in groups if all(_figure(c.text) for c in g)]


def _moved(cell: Cell, by: float) -> Cell:
    def at(b: Box) -> Box:
        return b[0] + by, b[1], b[2] + by, b[3]

    return replace(cell, bbox=at(cell.bbox), words=[(o, at(b)) for o, b in cell.words]) if by else cell


def _blocks(lines: Sequence[Line]) -> list[list[int]]:
    """The holdings of a page that take several lines, as the numbers of their lines."""
    tops = [ln.bbox[1] for ln in lines]
    gaps = sorted({round(b - a, 1) for a, b in pairwise(tops) if b - a > 1})
    for wide in gaps:
        if not any(g > wide * WIDER for g in gaps):
            break
        split = _split(lines, wide + 0.05)
        found = []
        for k, block in enumerate(split):
            after = tops[split[k + 1][0]] - tops[block[-1]] if k + 1 < len(split) else wide * 9
            before = tops[block[0]] - tops[split[k - 1][-1]] if k else wide * 9
            if 2 <= len(block) <= MOST_LINES and min(before, after) > wide * WIDER:
                texts, figures = _columns(lines, block)
                if texts and len(figures) >= 2:
                    found.append((block, len(figures)))
        shapes = Counter(n for _, n in found)
        if shapes and shapes.most_common(1)[0][1] >= BLOCKS:
            return [b for b, _ in found]
    return _pairs(lines)


def _pairs(lines: Sequence[Line]) -> list[list[int]]:
    """Holdings without white space between them: under a row that starts with its quantity or its code, a
    line with a few figures more, each below one of the row: "350 | NETFLIX INC | 30,162 | 33,653" /
    "| 86.18 | 96.15"."""
    found: list[list[int]] = []
    for i, (line, under) in enumerate(pairwise(lines)):
        figures, more = ([c for c in ln.cells if _figure(c.text)] for ln in (line, under))
        if (
            under.bbox[1] - line.bbox[1] <= h.TITLE_GAP
            and 1 <= len(more) < len(figures)
            and len(figures) < len(line.cells)
            and not _over(line.cells[0].bbox, under.bbox)
            and all(
                any(_over(c.bbox, o.bbox) for o in (figures if c in more else line.cells))
                for c in under.cells
            )
        ):
            found.append([i, i + 1])
    return found if len(found) >= BLOCKS else []


def joined(page: PageInfo) -> tuple[PageInfo, PageInfo]:
    """The page to read and the page as printed, for the evidence: the same one, unless more holdings are read
    with each of them on one line. Then the same line of the second one holds all that is printed of it."""
    found = merged(page)
    if found is None:
        return page, page
    one, printed = found
    proven, before = len(h.read_page(one)), len(h.read_page(page))
    if proven > before * WIDER:  # a few more may be the purchases of a holding already read
        return one, printed
    rows, seen = (len(columns.read_rows(p, columns.guess_columns(p))) for p in (one, page))
    return (one, printed) if proven == before == 0 and rows >= max(seen, BLOCKS) else (page, page)


def merged(page: PageInfo) -> tuple[PageInfo, PageInfo] | None:
    """``page`` with each holding on the line that prints most of it, the other lines of it blank; and with
    that line as the sum of them."""
    lines = list(page.lines)
    blocks = _blocks(lines)
    if not blocks:
        return None
    wide = max(ln.bbox[2] for ln in lines) + 50
    flags = Counter(
        c.text for b in blocks for i in b for c in lines[i].cells[1:] if re.fullmatch(r"[A-Za-z]", c.text)
    )
    stacked: list[tuple[Box, int]] = []  # columns with two figures above each other, and how many
    out, printed = list(lines), list(lines)
    for block in blocks:
        texts, figures = _columns(lines, block)
        cells: list[Cell] = []
        main = max(block, key=lambda i: sum(_figure(c.text) for c in lines[i].cells))
        top, bottom = lines[main].bbox[1], lines[main].bbox[3]
        for group in texts:
            words = [c.text for c in group if flags[c.text] < BLOCKS]
            x0, x1 = min(c.bbox[0] for c in group), max(c.bbox[2] for c in group)
            if words:
                cells.append(Cell(" ".join(words), (x0, top, x1, bottom)))
        for group in figures:
            for rank, cell in enumerate(group):
                x0, _, x1, _ = _moved(cell, rank * wide).bbox
                cells.append(Cell(cell.text, (x0, top, x1, bottom)))
            if len(group) > 1:
                box = (min(c.bbox[0] for c in group), 0.0, max(c.bbox[2] for c in group), 0.0)
                stacked.append((box, len(group)))
        for i in block:
            out[i] = replace(lines[i], cells=[Cell("", lines[i].bbox)])
        printed[main] = replace(lines[main], cells=[c for i in block for c in lines[i].cells])
        out[main] = replace(lines[main], cells=sorted(cells, key=lambda c: c.bbox[0]))
    _titles(lines, out, blocks[0][0], stacked, wide)
    return replace(page, lines=out), replace(page, lines=printed)


def _titles(
    lines: Sequence[Line], out: list[Line], first: int, stacked: Sequence[tuple[Box, int]], wide: float
) -> None:
    """Moves the titles of the second and third figures of a column with them."""
    above = [
        (i, cell)
        for i in range(max(0, first - TITLE_LINES), first)
        if not any(h._NUMBER.match(c.text) for c in lines[i].cells)
        for cell in lines[i].cells
    ]
    for i, cell in above:
        under = [n for box, n in stacked if _over(box, cell.bbox)]
        if len(under) < BLOCKS:
            continue
        same = [c for _, c in above if _over(c.bbox, cell.bbox)]
        # "Quantity" / "Price ($)" over two figures: the last titles belong to the last figures
        rank = same.index(cell) - (len(same) - Counter(under).most_common(1)[0][0])
        if rank > 0:
            moved = _moved(cell, rank * wide)
            out[i] = replace(out[i], cells=[moved if c is cell else c for c in out[i].cells])
