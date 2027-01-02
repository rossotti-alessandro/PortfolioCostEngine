"""Holdings kept as an account: the movements of each security, then what is left (SC-5.103).

Yearly accounts of trusts and charities often print a block for each security: a row with its name and the
opening holding, a row for each purchase or sale, and a last row of figures alone, the closing holding.
A block is read only when its quantities add up to the closing one. When the closing values of all blocks also
add up to a figure the document prints, the list is ``proven``; otherwise a person checks it. Securities sold
completely are left out."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from . import holdings as h
from .layout import Line, PageInfo

_WORD = re.compile(r"[^\W\d_]{2}")
# a row that says what happened, below a name that stands alone
_MOVEMENT = re.compile(r"^\W*(?:\d{1,2}[/.]\d{1,2}[/.]\d{2,4}|(?:to )?(?:purchase|sale)\b)", re.I)
_DATE = re.compile(r"^\d{1,2}[/.]\d{1,2}[/.]\d{2,4}$")
BLOCK_ROWS = 12  # from the closing row up to the name
LEAST = 3  # blocks with a sale: without them a sub-total under several holdings looks the same
COLUMN = 4.0  # points between the right edges of the figures of one column


@dataclass
class _Block:
    name: str
    closing: h.Row
    left: Decimal  # quantity still held
    sold: bool  # a part or all of it
    first: int  # line of the name


@dataclass
class Accounts:
    """Position in the pages -> the holdings there."""

    rows: dict[int, list[h.Holding]] = field(default_factory=dict)
    proven: bool = False


def _under(row: h.Row, closing: h.Number) -> Decimal | None:
    """The figure of ``row`` in the column of the closing quantity."""
    over = [n for n in row.numbers if n.x0 <= closing.x1 and closing.x0 <= n.x1]
    return over[0].amounts[0] if over and over[0].amounts else None


def _name(lines: Sequence[Line], at: int) -> str:
    """The words of the row, or of the line above when the row only says what happened."""
    words = [c.text for c in lines[at].cells if _WORD.search(c.text)]
    if at and (not words or _MOVEMENT.match(lines[at].text)):
        words = [c.text for c in lines[at - 1].cells if _WORD.search(c.text)] or words
    return words[0].strip()


def _same(row: h.Row, closing: h.Row) -> bool:
    """Whether the closing row prints all figures of ``row`` but the quantity once more."""
    again = [n.amounts for n in closing.numbers[1:]]
    return all(again) and [n.amounts for n in row.numbers[-len(again) :]] == again


def _blocks(page: PageInfo) -> list[_Block]:
    rows, found, stop = h._Page(page).rows, [], 0
    for i, closing in enumerate(rows):
        quantity = next(iter(closing.numbers), None)
        if len(closing.numbers) < 2 or not quantity.amounts or _WORD.search(page.lines[closing.line].text):
            continue
        left, total, least, first = quantity.amounts[0], Decimal(0), Decimal(0), None
        above = [r for r in rows[max(stop, i - BLOCK_ROWS) : i] if r.numbers]
        for row in reversed(above):
            if (amount := _under(row, quantity)) is None:
                continue
            total, least = total + amount, min(least, amount)
            if total == left and amount > 0 and _WORD.search(page.lines[row.line].text):
                first = (row.line, least < 0)
        if (
            not first
            and above
            and _same(above[-1], closing)
            and _WORD.search(page.lines[above[-1].line].text)
        ):
            first = (above[-1].line, False)  # the quantity is printed rounded, or misread on a scan
        if first:
            # a long name goes on below its figures: "(now International Public Partners)"
            more = [r for r in rows[first[0] + 1 : closing.line] if not r.numbers]
            name = " ".join([_name(page.lines, first[0]), *(page.lines[r.line].text for r in more)])
            found.append(_Block(name.strip(), closing, left, first[1], first[0]))
        stop = i + 1
    return found


def _single(page: PageInfo, blocks: Sequence[_Block], quantity: h.Number, edge: int) -> list[_Block]:
    """Securities without movements, of which some accounts print one row only."""
    inside = {n for b in blocks for n in range(b.first, b.closing.line + 1)}
    out = []
    for row in h._Page(page).rows:
        left = _under(row, quantity)
        if row.line in inside or not left or left < 0 or _value(row, edge) is None:
            continue
        if _WORD.search(page.lines[row.line].text):
            out.append(_Block(_name(page.lines, row.line), row, left, False, row.line))
    return out


def _value(row: h.Row, edge: int) -> Decimal | None:
    over = [n for n in row.numbers[1:] if abs(n.x1 - edge) <= COLUMN and n.amounts]
    return over[0].amounts[0] if over else None


def read(pages: Sequence[PageInfo]) -> Accounts:
    """The holdings of a document that keeps an account of each security; nothing for other documents."""
    blocks = [_blocks(page) for page in pages]
    every = [b for found in blocks for b in found]
    if sum(b.sold for b in every) < LEAST:
        return Accounts()
    # a sale also prints proceeds and profit: the value is the last figure of the rows without one
    edges = Counter(round(b.closing.numbers[-1].x1) for b in every if not b.sold)
    if not edges:
        return Accounts()
    edge = edges.most_common(1)[0][0]
    sold = [b.closing.numbers[0] for b in every if b.sold]
    quantity = h.Number("", min(n.x0 for n in sold), max(n.x1 for n in sold))
    out, total = Accounts(), Decimal(0)
    for i, (page, found) in enumerate(zip(pages, blocks, strict=True)):
        found = [b for b in found if _under(b.closing, quantity) == b.left]
        if not found:
            continue
        for b in sorted([*found, *_single(page, found, quantity, edge)], key=lambda b: b.closing.line):
            value = _value(b.closing, edge)
            if b.left and value and value > 0:
                total += value
                out.rows.setdefault(i, []).append(
                    h.Holding(b.name, value, b.closing.line, "list", quantity=b.left)
                )
    printed = {a for page in pages for row in h._Page(page).rows for n in row.numbers for a in n.amounts}
    out.proven = total in printed
    return out
