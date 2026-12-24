"""Column-band headers and group rows: context a figure's label lacks, read from the page's own lines.

The finder labels a figure from the cells left of it and the header text right above it. Header rows often
print left-aligned titles over right-aligned figures, so a figure sits under no header text at all ("Prezzo
in GBP" at x 221-270 over "38.00" at x 283-302), and a group row ("Call money", "Equities - outside
Switzerland") is printed once over several rows. Read by bands instead of overlap: a header cell owns the
band from its left edge to the next header cell's left edge.

``enrich`` ADDS to a fee fact's label the words of four independent pieces it lacks: the band header over
the figure, the band header of the column left of it, the title of the label column and the group row
above. It never changes a value, never adds or removes a fact and never removes a word. The rule's label is
kept in ``extra["label_rule"]``. A bare figure (no currency, no unit) whose row label or band header prints
the percent unit once and no currency ("Comm. %", "Kosten in %") is typed as a rate.
"""

from __future__ import annotations

import re
from decimal import Decimal

from . import finder
from .layout import Cell, Line, PageInfo
from .models import Fact
from .numbers import find_numbers
from .tablemodel import FEE_KINDS, _words

_PART = 140  # characters of one piece kept in a label
_NUM_PCT = re.compile(r"\d[\d.,'’]*\s*%")


def band_headers(lines: list[Line], i: int, xc: float) -> tuple[str, str]:
    """(header over the value, header of the column left of it) by column BANDS, not by overlap.

    Header rows are the text-only rows (no figure) with at least two cells just above the figure's block of
    rows; up to three are stacked (a spanning title over a sub-title). The left neighbour's header names the
    label column or the product of a table printed side by side with another ("Future FTSE" | "Opzioni")."""
    over: list[str] = []
    left: list[str] = []
    seen_header = False
    for j in range(i - 1, max(-1, i - 25), -1):
        cells = sorted(lines[j].cells, key=lambda c: c.bbox[0])
        texty = all(not find_numbers(c.text) for c in cells) and any(
            finder._has_letters(c.text) for c in cells
        )
        if not texty or len(cells) < 2:
            if seen_header:
                break
            continue
        seen_header = True
        k = max((n for n, c in enumerate(cells) if c.bbox[0] - 3 <= xc), default=None)
        if k is None:
            continue
        over.append(cells[k].text)
        if k > 0:
            left.append(cells[k - 1].text)
        if len(over) == 3:
            break
    return " ".join(reversed(over)), " ".join(reversed(left))


def group_above(lines: list[Line], i: int, label_x: float | None, vals_by_line: list[list]) -> str:
    """The nearest row above that starts in the label column and prints no value: a group row (a product,
    a sub-section) whose children are the rows below it."""
    if label_x is None:
        return ""
    for j in range(i - 1, max(-1, i - 40), -1):
        ln = lines[j]
        first = ln.cells[0]
        if abs(first.bbox[0] - label_x) > 6 or not finder._has_letters(first.text):
            continue
        if vals_by_line[j] or any(find_numbers(c.text) for c in ln.cells):
            continue
        if len(ln.text.split()) <= 12:
            return ln.text
    return ""


def _inside(b: tuple[float, ...], x: float, y: float, pad: float = 2.0) -> bool:
    return b[0] - pad <= x <= b[2] + pad and b[1] - pad <= y <= b[3] + pad


def text_cells_and_rows(
    lines: list[Line], vals_by_line: list[list[finder._Val]]
) -> tuple[list[Cell], dict[int, list[tuple[float, float]]]]:
    """The cells that hold words and no value, and per cell (by id) the x-spans of the values on its line."""
    value_cells = {id(v.cell) for vs in vals_by_line for v in vs}
    text_cells = [
        c for ln in lines for c in ln.cells if id(c) not in value_cells and finder._has_letters(c.text)
    ]
    rows: dict[int, list[tuple[float, float]]] = {}
    for ln, vs in zip(lines, vals_by_line, strict=True):
        for c in ln.cells:
            rows[id(c)] = [(w.bbox[0], w.bbox[2]) for w in vs]
    return text_cells, rows


def _pieces(page: PageInfo, bboxes: list[tuple[list[float], Decimal]]) -> list[list[str]]:
    """For each (fact box, value) on the page: band header, left band header, label-column title, group."""
    lines = sorted(page.lines, key=lambda ln: (ln.bbox[1], ln.bbox[0]))
    vals_by_line = [finder._values(ln) for ln in lines]
    text_cells, rows = text_cells_and_rows(lines, vals_by_line)
    out: list[list[str]] = []
    for box, value in bboxes:
        x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
        hit = next(
            (
                (i, cell, n)
                for i, ln in enumerate(lines)
                for cell in ln.cells
                if _inside(cell.bbox, x, y)
                for n in find_numbers(cell.text)
                if abs(n.value) == value and _inside(finder._num_bbox(cell, n), x, y)
            ),
            None,
        )
        if hit is None:
            out.append([])
            continue
        i, cell, n = hit
        v = finder._Val(n, cell, finder._num_bbox(cell, n))
        h = finder._height(lines[i])
        label_cells, _ = finder._label_cells(text_cells, v, h, rows)
        hband, hleft = band_headers(lines, i, (v.bbox[0] + v.bbox[2]) / 2)
        header, *_ = finder._header_above(lines, i, v, vals_by_line, None)
        labcol = ""
        if label_cells:
            lv = finder._Val(n, label_cells[0], label_cells[0].bbox)
            labcol, *_ = finder._header_above(lines, i, lv, vals_by_line, None)
        label_x = min((c.bbox[0] for c in label_cells), default=None)
        row = " ".join(c.text for c in label_cells if c is not cell)
        out.append(
            [
                hband,
                hleft if hleft != hband else "",
                labcol if labcol != header else "",
                group_above(lines, i, label_x, vals_by_line),
                "%" if _percent(row) or _percent(hband) else "",
            ]
        )
    return out


def _percent(text: str) -> bool:
    """The text prints the percent unit once, not as part of a figure, and no currency ("Comm. %",
    "Kosten in %"): a bare figure in its row or band is a rate. "in CHF / in %" is ambiguous."""
    rest = _NUM_PCT.sub(" ", text)
    return rest.count("%") == 1 and not finder.CURRENCY_HEADER.search(rest)


def enrich(facts: list[Fact], pages: list[PageInfo], kinds: frozenset[str] = FEE_KINDS) -> int:
    """Append to each fee fact's label the band headers, label-column title and group row words it lacks.
    Returns how many labels changed."""
    changed = 0
    for page in pages:
        mine = [
            f
            for f in facts
            if f.kind in kinds
            and f.value is not None
            and f.evidence
            and f.evidence.page == page.number
            and f.evidence.bbox
        ]
        if not mine:
            continue
        for f, pieces in zip(
            mine, _pieces(page, [(f.evidence.bbox, abs(Decimal(f.value))) for f in mine]), strict=True
        ):
            *pieces, unit = pieces or ["", "", "", "", ""]
            printed = str(f.extra.get("printed", ""))
            if (
                unit
                and f.field == "amount"
                and not f.currency
                and not f.extra.get("unit")
                and abs(Decimal(f.value)) <= 100
                and not finder.CURRENCY_HEADER.search(printed)
            ):
                f.field = "rate_pct"
                f.extra["unit"] = "%"
            have = _words(f"{f.label} {f.evidence.snippet}")
            add: list[str] = []
            for part in pieces:
                new = _words(part) - have
                if part and new:
                    add.append(" ".join(part.split())[:_PART])
                    have |= new
            if add:
                f.extra.setdefault("label_rule", f.label)
                f.label = f"{f.label} | {' | '.join(add)}"
                changed += 1
    return changed
