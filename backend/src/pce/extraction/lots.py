"""Purchase lots, added up by the page itself (SC-5.90).

American statements print one row for each purchase of a product ("Acquired 03/21/19 | 1,748.07600 | ...",
"Reinvestments | ..."), then a "Total" row, with the product's name above or beside the first lot. The holding
is the total, not the lots. ``whole`` gives the same pages with every such group as one plain row: the lots
are blanked and the total stands under the product's name. Only lots that add up to their total in two columns
or more are joined. Other statements print the holding first and its lots below it ("LOT 1", "LOT 2"): these
are blanked when they repeat a figure of the holding in its column, its price (SC-5.99). Line numbers stay
the same, so evidence still points at the printed rows."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal

from . import holdings as h
from .layout import Cell, Line, PageInfo

_REINVESTED = re.compile(r"^(?:dividend |(?:short|long)[- ]term )?reinvest(?:ments?|ed)\b", re.I)
_LOT = re.compile(
    r"^(?:(?:acquired|purchased|bought)\b[\s:]*)?[-*]*\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|" + _REINVESTED.pattern,
    re.I,
)
_LOT_DATE = re.compile(r"\s+(?:\d{1,2}/\d{1,2}/\d{2,4}|[—–])$")  # of a first lot beside the name
_ACQUIRED = re.compile(r"^(?:acquired|purchased|bought)\b", re.I)
_SUM = re.compile(r"^total(?: (?:covered|non-?covered|(?:short|long)[- ]term))?$", re.I)
_PURCHASES = re.compile(
    r"^(?:(?:short|long)[- ]term )?purchases$", re.I
)  # the lots without what was reinvested
_NUMBERED = re.compile(r"^(?:tax )?lot #?\d+\b", re.I)  # "LOT 12", below the holding it is part of
_KIND = re.compile(
    r"^(?:client investment|total reinvested|(total quantity))$", re.I
)  # right after the quantity
_CONTINUED = re.compile(r"\((?:continued|cont\.?)\)$", re.I)  # "Mutual Funds (continued)", a heading
_WORD = re.compile(r"[^\W\d_]{3}")
_BARE_CODE = re.compile(r"^(?:(?:CUSIP|ISIN)\s+)?((?=\w*\d)[A-Z0-9]{9,12}|[A-Z]{3,5})$")
BLOCK_LINES = 10  # name, terms and code above the first lot
FOOTER_LINES = 12  # below the last lot of a page


@dataclass
class _Group:
    """A total, the lots above it and the lines that name the product."""

    lots: list[tuple[int, h.Row]] = field(default_factory=list)  # (page, row), last one first
    names: list[tuple[int, h.Row]] = field(default_factory=list)  # first line first
    beside: bool = False  # the first lot stands beside the name


def _before(row: h.Row) -> str:
    """What a row prints before its first figure."""
    first = min((n.x0 for n in row.numbers), default=float("inf"))
    return " ".join(w.text for w in row.words if w.x0 < first).strip()


def _is_lot(row: h.Row) -> bool:
    text = _before(row)
    m = _LOT.match(text)
    return len(row.numbers) >= 2 and bool(m) and not _WORD.search(text[m.end() :])


def _under(row: h.Row, total: h.Row) -> int:
    """How many figures of ``row`` stand in the columns of ``total``."""
    return sum(any(abs(n.x1 - t.x1) <= h.SAME_COLUMN for t in total.numbers) for n in row.numbers)


def _adds_up(lots: Sequence[h.Row], total: h.Row) -> bool:
    found = 0
    for t in total.numbers:
        column = [next((n for n in r.numbers if abs(n.x1 - t.x1) <= h.SAME_COLUMN), None) for r in lots]
        if "%" in t.text or not t.amounts or not t.amounts[0] or not all(n and n.amounts for n in column):
            continue
        added = sum((n.amounts[0] for n in column if n), Decimal(0))
        found += abs(added - t.amounts[0]) <= Decimal("0.01") * len(lots)
    return found >= 2


def _is_title(row: h.Row) -> bool:
    if h._CODE.search(" ".join(c.text for c in row.cells)):
        return False  # "VANGUARD MEGA CAP VALUE ETF | Security Identifier: MGV"
    return sum(h._role(c.text) is not None for c in row.cells) >= 2


def _names_above(rows: list[h.Row], line: int, total: h.Row) -> tuple[list[h.Row], h.Row | None]:
    """The lines of text above ``line`` that begin where it does, and the row of figures they stop at."""
    names: list[h.Row] = []
    left = rows[line].words[0].x0 if rows[line].words else 0.0
    for row in reversed(rows[max(0, line - BLOCK_LINES) : line]):
        if _under(row, total) >= 2:
            return names, row
        if _is_title(row):
            break
        beside = bool(row.words) and abs(row.words[0].x0 - left) <= h.SAME_COLUMN
        if beside and _WORD.search(" ".join(w.text for w in row.words)):
            names.insert(0, row)
    return names, None


def _lots_above(rows: list[h.Row], line: int, total: h.Row, skip: int = 0) -> tuple[list[h.Row], int]:
    """The lots right above ``line`` (``skip``: lines of text allowed below them), and where they begin."""
    lots: list[h.Row] = []
    first = line
    for row in reversed(rows[:line]):
        if _is_lot(row) and _under(row, total) >= 2:
            lots.append(row)
            first = row.line
        elif (_SUM.match(_before(row)) and not lots) or _PURCHASES.match(_before(row)):
            continue
        elif _WORD.search(" ".join(w.text for w in row.words)):
            if lots or skip <= 0:
                break
            skip -= 1
    return lots, first


def _group(rows: list[list[h.Row]], p: int, total: h.Row) -> _Group | None:
    """The lots that ``total`` adds up, on its page and, when they begin there, on the page before."""
    group = _Group()
    lots, first = _lots_above(rows[p], total.line, total)
    group.lots = [(p, r) for r in lots]
    names, stop = _names_above(rows[p], first, total)
    if lots and stop and _WORD.search(_before(stop)) and _adds_up([*lots, stop], total):
        group.lots.append((p, stop))
        group.names, group.beside = [(p, stop), *((p, r) for r in names)], True
        return group
    if lots and _adds_up(lots, total):
        group.names = [(p, r) for r in names]
        return group
    if p == 0 or stop:
        return None
    more, first = _lots_above(rows[p - 1], len(rows[p - 1]), total, FOOTER_LINES)
    if not more:
        return None
    names, stop = _names_above(rows[p - 1], first, total)
    if not _adds_up([*lots, *more], total):
        if not (stop and _WORD.search(_before(stop)) and _adds_up([*lots, *more, stop], total)):
            return None
        more, names, group.beside = [*more, stop], [stop, *names], True
    group.lots += [(p - 1, r) for r in more]
    group.names = [(p - 1, r) for r in names]
    return group


def _name(names: Sequence[h.Row], texts: Sequence[str]) -> tuple[str, str | None]:
    """The name over its lines, up to the terms of a bond, and the product's code. ``texts``: the lines as
    printed; where one labels the code ("CUSIP: 461418444"), that line begins the name."""
    labelled = [m.group(1) for t in texts for m in h._CODE.finditer(t)]
    if labelled:
        code = next((c for c in labelled if any(ch.isdigit() for ch in c)), labelled[0])
        return next(
            (n for r, t in zip(names, texts, strict=True) if h._CODE.search(t) and (n := h._joined(r.words))),
            "",
        ), code
    code = next((m.group(1) for t in reversed(texts) if (m := _BARE_CODE.match(t))), None)
    kept: list[str] = []
    for t in (_before(r) or " ".join(w.text for w in r.words) for r in names):
        if kept and (re.search(r"\d", t) or _BARE_CODE.match(t)):
            break
        kept.append(_LOT_DATE.sub("", t))
    return " ".join(kept), code


def _blank(line: Line) -> Line:
    return replace(line, cells=[Cell("", line.bbox)])


def _repeats(lot: h.Row, held: h.Row) -> bool:
    """Whether a lot prints a figure of the holding in the same column: its price."""
    return any(
        n.amounts and n.amounts == t.amounts and abs(n.x1 - t.x1) <= h.SAME_COLUMN
        for n in lot.numbers
        for t in held.numbers
        if "%" not in t.text
    )


def _without_numbered(pages: Sequence[PageInfo]) -> list[PageInfo]:
    """``pages`` without the numbered lots of a holding printed above them, on its page or the one before."""
    if not any(_NUMBERED.match(ln.text) for page in pages for ln in page.lines):
        return list(pages)
    out: list[PageInfo] = []
    above: list[h.Row] = []
    for page in pages:
        lines = list(page.lines)
        for row in h._Page(page).rows:
            if not _NUMBERED.match(lines[row.line].text):
                above.append(row)
            elif held := next((r for r in reversed(above) if _repeats(row, r)), None):
                lines[row.line] = _blank(lines[row.line])
                above = [*above[above.index(held) :]]
        out.append(replace(page, lines=lines))
    return out


def _without_kinds(pages: Sequence[PageInfo]) -> list[PageInfo]:
    """``pages`` with "169.0000 | Client investment | ..." under the product's name as a row of that name. Of
    several such rows the last one, their total, stands; it takes the price all of them print."""
    out: list[PageInfo] = []
    for page in pages:
        lines = list(page.lines)
        kinds = {
            i: m for i, ln in enumerate(lines) if len(ln.cells) > 3 and (m := _KIND.match(ln.cells[1].text))
        }
        for last in (i for i in kinds if i + 1 not in kinds):
            first = next(i for i in range(last, -1, -1) if i - 1 not in kinds)
            names: list[int] = []
            for i in range(first - 1, max(-1, first - BLOCK_LINES), -1):
                # the lines of text above, each with at most the product's code beside it
                if (
                    i in kinds
                    or len(lines[i].cells) > 2
                    or not re.search(r"[A-Za-z]", lines[i].text)
                    or _CONTINUED.search(lines[i].text)
                ):
                    break
                if abs(lines[i].cells[0].bbox[0] - lines[first - 1].cells[0].bbox[0]) > h.SAME_COLUMN:
                    break
                names.insert(0, i)
            if not names or (last > first and not kinds[last].group(1)):
                continue
            cells = list(lines[last].cells)
            (x0, y0, x1, y1), after = cells[1].bbox, cells[2].bbox[0]
            name = " ".join(lines[i].cells[0].text for i in names)
            cells[1] = Cell(name, (x0, y0, max(x1, after - 2 * h.COLUMN_GAP), y1))
            for c in lines[first].cells if last > first else ():
                same = [
                    o
                    for i in range(first, last)
                    for o in lines[i].cells
                    if o.text == c.text and abs(o.bbox[2] - c.bbox[2]) <= h.SAME_COLUMN
                ]
                alone = all(abs(o.bbox[2] - c.bbox[2]) > h.SAME_COLUMN for o in cells)
                if len(same) == last - first and alone and h._NUMBER.match(c.text):
                    cells.append(Cell(c.text, (c.bbox[0], cells[0].bbox[1], c.bbox[2], cells[0].bbox[3])))
            cells.sort(key=lambda c: c.bbox[0])
            lines[last] = replace(lines[last], cells=cells)
            for i in [*names, *range(first, last)]:
                lines[i] = _blank(lines[i])
        out.append(replace(page, lines=lines))
    return out


def whole(pages: Sequence[PageInfo]) -> list[PageInfo]:
    """``pages`` with each group of purchase lots as one row; pages without lots as they are."""
    pages = _without_kinds(_without_numbered(pages))
    rows = [h._Page(page).rows for page in pages]
    lotted = [any(map(_is_lot, r)) for r in rows]
    lines = [list(page.lines) for page in pages]
    used: set[tuple[int, int]] = set()

    def write_name(p: int, names: Sequence[tuple[int, h.Row]], row: h.Row) -> None:
        """The product's name and code, together right above its figures; without room there, beside them."""
        name, code = _name([r for _, r in names], [pages[q].lines[r.line].text for q, r in names])
        if not name:
            return
        for q, r in names:
            lines[q][r.line] = _blank(pages[q].lines[r.line])
        above = pages[p].lines[row.line - 1] if row.line else None
        left = min(pages[q].lines[r.line].bbox[0] for q, r in names)
        if above is None or not lines[p][row.line - 1].text == "":
            x0, y0, x1, y1 = lines[p][row.line].cells[0].bbox
            lines[p][row.line].cells[0] = Cell(f"{name} ({code})" if code else name, (x0, y0, x1, y1))
            return
        y0, y1, right = above.bbox[1], above.bbox[3], max(n.x1 for n in row.numbers)
        cells = [Cell(name, (left, y0, left + 100, y1))]
        if code:
            cells.append(Cell(f"Security Identifier: {code}", (right, y0, right + 60, y1)))
        lines[p][row.line - 1] = replace(above, cells=cells)

    for p, page_rows in enumerate(rows):
        if not (lotted[p] or (p and lotted[p - 1])):
            continue
        for total in page_rows:
            if not _SUM.match(_before(total)) or len(total.numbers) < 2:
                continue
            group = _group(rows, p, total)
            if group is None or any((q, r.line) in used for q, r in group.lots):
                continue
            # "Total Covered" above "Total": the last one counts
            after = page_rows[total.line + 1] if total.line + 1 < len(page_rows) else None
            if after and _SUM.match(_before(after)) and _adds_up([total], after):
                lines[p][total.line] = _blank(pages[p].lines[total.line])
                continue
            cells = list(pages[p].lines[total.line].cells)
            figures = min(n.x0 for n in total.numbers)
            cells = [Cell("", c.bbox) if c.bbox[2] <= figures else c for c in cells]
            # the price stands on the lots only, and not on what was reinvested
            for n in next((r for _, r in group.lots if not _REINVESTED.match(_before(r))), total).numbers:
                alone = all(abs(n.x1 - t.x1) > h.SAME_COLUMN for t in total.numbers)
                if (
                    alone
                    and "%" not in n.text
                    and all(
                        any(n.amounts == o.amounts and abs(n.x1 - o.x1) <= h.SAME_COLUMN for o in r.numbers)
                        for _, r in group.lots
                        if not _REINVESTED.match(_before(r))
                    )
                ):
                    y0, y1 = cells[0].bbox[1], cells[0].bbox[3]
                    cells.append(Cell(n.text, (n.x0, y0, n.x1, y1)))
            cells.sort(key=lambda c: c.bbox[0])
            lines[p][total.line] = replace(pages[p].lines[total.line], cells=cells)
            for q, r in group.lots:
                used.add((q, r.line))
                lines[q][r.line] = _blank(pages[q].lines[r.line])
            first = group.lots[-1]
            for q in range(first[0], p + 1):  # the subtotal of the lots counts no more
                for r in rows[q][first[1].line if q == first[0] else 0 : total.line if q == p else None]:
                    if _PURCHASES.match(_before(r)):
                        lines[q][r.line] = _blank(pages[q].lines[r.line])
            write_name(p, group.names, total)
        for row in page_rows:
            if _is_lot(row) and _ACQUIRED.match(_before(row)) and (p, row.line) not in used:
                write_name(p, [(p, r) for r in _names_above(page_rows, row.line, row)[0]], row)
    return [replace(page, lines=new) for page, new in zip(pages, lines, strict=True)]
