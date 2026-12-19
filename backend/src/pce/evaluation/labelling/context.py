"""Every number printed on a page, with everything around it that could say what kind of number it is.

The finder (SC-5.8) builds one label per value and drops values with no fee word nearby. Here nothing is
dropped: each printed number becomes a ``Candidate`` that carries every piece of context a labeller may
use, each one read separately so methods can be compared by which pieces they read:

    own       text before the number in its own cell          ("Depotgebühr 0.25%")
    row       the row label left of the value, wrapped lines joined (finder)
    lineleft  everything printed left of the value on its line, figures included ("fino a 10")
    right     text right of the number on its line             ("p.a.", "per order", "min.")
    line      the whole printed line
    hdr       the nearest column header above the value (finder)
    hdrs      the stacked column headers above it (spanning header over sub-header, up to three)
    hband     the column headers whose band (left edge to next header's left edge) holds the value
    hleft     the header of the band left of it (label column, or the product of side-by-side tables)
    labcol    the title of the label column ("Voci di costo", "Service")
    group     the nearest group row above in the label column (a product or sub-section name)
    heading   the section path above (finder)
    title     the page title (first short line)
    above     the three lines above the row

On clean copies each candidate is also tied to the gold figure printed at its spot (same value, box holds
the gold box centre): that is the training label for the learned methods and the key for error analysis.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ...extraction import finder
from ...extraction.layout import Line, PageInfo
from ...extraction.numbers import PrintedNumber, find_numbers
from ..metrics import GoldItem, to_decimal

FIELDS = (
    "own",
    "row",
    "lineleft",
    "right",
    "line",
    "hdr",
    "hdrs",
    "hband",
    "hleft",
    "labcol",
    "group",
    "heading",
    "title",
    "above",
)


@dataclass
class Candidate:
    page: int
    num: PrintedNumber
    bbox: tuple[float, float, float, float]
    line_text: str
    engine: str
    confidence: float
    accepted: bool  # the finder's own value rule (rates, money-looking amounts, no band limits)
    weak: bool  # a bare integer alone in a cell (an amount only under an amount header)
    in_table: bool
    x_rel: float  # value centre across the page, 0..1
    ctx: dict[str, str] = field(default_factory=dict)
    gold: int | None = None  # index of the gold figure printed here (clean copies only)

    def text(self, parts: tuple[str, ...]) -> str:
        return " ".join(self.ctx[p] for p in parts if self.ctx.get(p))


def _header_stack(lines: list[Line], i: int, v: finder._Val, vals_by_line: list[list]) -> list[str]:
    """Column headers above a value, nearest first: the first text over the column, then any text stacked
    right above it (a spanning header such as "Einmalige Kosten" over "in EUR | in %")."""
    col = (v.bbox[0] - 2, v.bbox[2] + 2)
    out: list[str] = []
    last_top: float | None = None
    for j in range(i - 1, max(-1, i - 20), -1):
        ln = lines[j]
        if any(finder._overlap(col, (w.bbox[0], w.bbox[2])) > 0 for w in vals_by_line[j]):
            if out:
                break
            continue
        hits = [
            c
            for c in ln.cells
            if finder._overlap(col, (c.bbox[0], c.bbox[2])) > 0
            and finder._has_letters(c.text)
            and not find_numbers(c.text)
        ]
        if not hits:
            if out:
                break
            continue
        if last_top is not None and last_top - hits[0].bbox[3] > 2.5 * finder._height(ln):
            break
        out.append(hits[0].text)
        last_top = hits[0].bbox[1]
        if len(out) == 3:
            break
    return out


def _band_headers(lines: list[Line], i: int, xc: float, h: float) -> tuple[str, str]:
    """(header over the value, header of the column left of it) by column BANDS, not by overlap.

    Header rows print left-aligned titles over right-aligned figures, so a figure often sits under no
    header text at all ("Prezzo in GBP" at x 221-270 over "38.00" at x 283-302). A header cell owns the band
    from its left edge to the next header cell's left edge. Header rows are the text-only rows (no figure)
    with at least two cells just above the figure's block of rows; up to three are stacked (a spanning title
    over a sub-title). The left neighbour's header names the label column or the product of a table printed
    side by side with another ("Future FTSE" | "Opzioni")."""
    over: list[str] = []
    left: list[str] = []
    seen_header = False
    for j in range(i - 1, max(-1, i - 25), -1):
        ln = lines[j]
        cells = sorted(ln.cells, key=lambda c: c.bbox[0])
        texty = all(not find_numbers(c.text) for c in cells) and any(
            finder._has_letters(c.text) for c in cells
        )
        if not texty:
            if seen_header:
                break
            continue
        if len(cells) < 2:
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


def _group_above(lines: list[Line], i: int, label_x: float | None, vals_by_line: list[list]) -> str:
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


def _title(lines: list[Line]) -> str:
    for ln in lines[:8]:
        t = ln.text.strip()
        if finder._has_letters(t) and len(t.split()) <= 12 and not find_numbers(t):
            return t
    return ""


def _gold_index(n: PrintedNumber, bbox: tuple, gold: list[GoldItem]) -> int | None:
    for k, g in enumerate(gold):
        want = to_decimal(g.value) if g.value is not None else None
        if want is None or g.bbox is None or abs(want) != abs(n.value):
            continue
        cx, cy = (g.bbox[0] + g.bbox[2]) / 2, (g.bbox[1] + g.bbox[3]) / 2
        if bbox[0] - 1 <= cx <= bbox[2] + 1 and bbox[1] - 1 <= cy <= bbox[3] + 1:
            return k
    return None


def candidates(pages: list[PageInfo], gold: list[GoldItem] | None = None) -> list[Candidate]:
    """Every printed number on the pages with its context pieces (and its gold figure when known)."""
    out: list[Candidate] = []
    for page in pages:
        lines = sorted(page.lines, key=lambda ln: (ln.bbox[1], ln.bbox[0]))
        vals_by_line = [finder._values(ln) for ln in lines]
        wrapped = finder._wrapped_rows(lines, vals_by_line)
        value_cells = {id(v.cell) for vs in vals_by_line for v in vs}
        text_cells = [
            c for ln in lines for c in ln.cells if id(c) not in value_cells and finder._has_letters(c.text)
        ]
        rows: dict[int, list[tuple[float, float]]] = {}
        for ln, vs in zip(lines, vals_by_line, strict=True):
            for c in ln.cells:
                rows[id(c)] = [(w.bbox[0], w.bbox[2]) for w in vs]
        title = _title(lines)
        for i, ln in enumerate(lines):
            h = finder._height(ln)
            left = ""
            for ci, cell in enumerate(ln.cells):
                for n in find_numbers(cell.text):
                    before = f"{left} {cell.text[: n.start]}"
                    after = cell.text[n.end :]
                    v = finder._Val(n, cell, finder._num_bbox(cell, n))
                    label_cells, _desc = finder._label_cells(text_cells, v, h, rows)
                    own = cell.text[: n.start].strip(" :-–|")
                    row = " ".join(c.text for c in label_cells if c is not cell).strip()
                    label_x = min((c.bbox[0] for c in label_cells), default=None)
                    header, _cell, *_ = finder._header_above(lines, i, v, vals_by_line, None)
                    top = min([v.bbox[1], *(c.bbox[1] for c in label_cells)])
                    labcol = ""
                    if label_cells:
                        lc = label_cells[0]
                        lv = finder._Val(n, lc, lc.bbox)
                        labcol, *_ = finder._header_above(lines, i, lv, vals_by_line, None)
                    right = " ".join(
                        [after.strip(), *(c.text for c in ln.cells[ci + 1 :] if not find_numbers(c.text))]
                    ).strip()
                    hband, hleft = _band_headers(lines, i, (v.bbox[0] + v.bbox[2]) / 2, h)
                    ctx = {
                        "own": own,
                        "row": row,
                        "right": right[:80],
                        "line": ln.text,
                        "hdr": header,
                        "hdrs": " ".join(reversed(_header_stack(lines, i, v, vals_by_line))),
                        "labcol": labcol if labcol != header else "",
                        "hband": hband,
                        "lineleft": " ".join(c.text for c in ln.cells if c.bbox[2] <= v.bbox[0] + 1)
                        + (f" {own}" if own else ""),
                        "hleft": hleft if hleft != hband else "",
                        "group": _group_above(lines, i, label_x, vals_by_line),
                        "heading": finder._heading_above(lines, i, vals_by_line, top, wrapped),
                        "title": title,
                        "above": " / ".join(x.text for x in lines[max(0, i - 3) : i]),
                    }
                    out.append(
                        Candidate(
                            page=page.number,
                            num=n,
                            bbox=v.bbox,
                            line_text=ln.text,
                            engine=ln.engine,
                            confidence=ln.confidence,
                            accepted=finder._accepted(n, before, after),
                            weak=finder._bare_amount(n, cell.text),
                            in_table=len(ln.cells) >= 2,
                            x_rel=((v.bbox[0] + v.bbox[2]) / 2) / max(page.width, 1.0),
                            ctx=ctx,
                            gold=_gold_index(n, v.bbox, gold) if gold else None,
                        )
                    )
                left = f"{left} {cell.text}"
    return _dedupe(out)


def _dedupe(cands: list[Candidate]) -> list[Candidate]:
    """A string drawn twice over itself (duplicated text layers) is one number."""
    out: list[Candidate] = []
    seen: set[tuple] = set()
    for c in cands:
        k = (c.page, c.num.value, round(c.bbox[0] / 2), round(c.bbox[1] / 2))
        if k not in seen:
            seen.add(k)
            out.append(c)
    return out


def words(s: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{3,}", s.lower()))
