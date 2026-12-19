"""Document structure: page regions, section tree, tables with columns and parent-child rows (SC-5.37).

``layout.read_pdf`` gives flat lines. Parsers need to know more about each line before they read a figure:

- **region**: ``header`` / ``footer`` (running heads, page numbers, disclaimers repeated on every page) or
  ``body``. A bank name in the running head is the issuer; a figure in it is never a fee.
- **section**: the path of headings above the line ("Fees > Custody > Securities"), as a tree with parent
  links. A worked example, a "not included" list or a VAT note is told apart by its section, not by
  guessing from one row.
- **table**: the table a line belongs to, its columns (each with the header text above it), the column of
  every cell, and the row's parent: an indented row, or a row under a group heading, is a child of that
  row; a total row says which rows it sums. A table that runs on to the next page keeps its columns.

Everything here is geometry and typography on lines already read: no model, no new dependency, a few
milliseconds per page. Born-digital pages give font size and weight (``layout.Cell.size`` / ``bold``);
OCR pages fall back to the box height. Scored on human-labelled pages by ``pce.evaluation.layout_bench``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from statistics import median

from .layout import Cell, Line, PageInfo
from .numbers import find_numbers

BAND = 0.09  # top and bottom share of the page where running heads and footers sit
EDGE = 0.045  # small print this close to the paper edge is a running head or footer whatever the gap
COL_GAP = 7.0  # whitespace in points that separates two table columns
ALIGN = 4.0  # points within which two edges count as aligned
TOTAL = re.compile(
    r"^\W*(sub-?)?(total|totale|totali|summe|gesamt|insgesamt|somme|totaux|zwischensumme|subtotale)\b", re.I
)
_NUMBERING = re.compile(r"^\s*(?:(?P<num>\d{1,2}(?:\.\d{1,2}){0,4})\.?|(?:[A-H]|[IVX]{1,4})[.)])\s+\S")
_PAGE_NO = re.compile(
    r"^\W*(?:page|seite|pagina|pag\.|p\.)?\s*\d{1,4}(?:\s*(?:of|von|di|de|/)\s*\d{1,4})?\W*$", re.I
)
_DIGITS = re.compile(r"\d+")
_WORD = re.compile(r"[^\W\d_]{2,}")


@dataclass
class Section:
    id: int
    title: str
    level: int  # 1 = top
    page: int
    line: int  # index of the heading line on its page
    parent: int | None = None


@dataclass
class Column:
    x0: float
    x1: float
    header: str = ""


@dataclass
class Row:
    page: int
    line: int
    cells: dict[int, str]  # column index -> text
    kind: str = "data"  # header | data | group | total
    parent: int | None = None  # index of the parent row in the same table
    indent: float = 0.0


@dataclass
class Table:
    id: int
    page: int
    columns: list[Column]
    rows: list[Row] = field(default_factory=list)
    continues: int | None = None  # id of the table that carries on on the next page

    def bbox_rows(self) -> tuple[int, int]:
        lines = [r.line for r in self.rows]
        return min(lines), max(lines)


@dataclass
class LineInfo:
    region: str = "body"  # header | footer | body
    heading: int | None = None  # section id when the line is itself a heading
    section: int | None = None  # innermost section the line sits in
    table: int | None = None
    row: int | None = None  # row index in that table
    columns: list[int | None] = field(default_factory=list)  # column of each cell, inside a table


@dataclass
class DocStructure:
    """Lines here are page *segments*: the part of a read line that falls in one block of the page. Two
    page columns read side by side give one line with cells from both; they are two segments here, each
    in its own column's reading order. ``info``, ``section_path`` and ``column_header`` take the read
    line and a cell index, so callers never deal with segments."""

    sections: list[Section]
    tables: list[Table]
    lines: dict[tuple[int, int], LineInfo]  # (page number, segment index) -> info
    origin: dict[tuple[int, int], tuple[int, int]] = field(
        default_factory=dict
    )  # segment -> (line, 1st cell)
    _segment: dict[tuple[int, int, int], int] = field(default_factory=dict)  # (page, line, cell) -> segment

    def __post_init__(self) -> None:
        for (page, seg), (line, first, _end) in self.origin.items():
            self._segment[(page, line, first)] = seg

    def segment(self, page: int, line: int, cell: int = 0) -> tuple[int, int]:
        """(segment index, cell index inside the segment) of a cell of a read line."""
        for k in range(cell, -1, -1):
            seg = self._segment.get((page, line, k))
            if seg is not None:
                return seg, cell - k
        return line, cell

    def info(self, page: int, line: int, cell: int = 0) -> LineInfo:
        seg, _ = self.segment(page, line, cell)
        return self.lines.get((page, seg), LineInfo())

    def section_path(self, page: int, line: int, cell: int = 0) -> list[str]:
        sid = self.info(page, line, cell).section
        path = []
        while sid is not None:
            path.append(self.sections[sid].title)
            sid = self.sections[sid].parent
        return path[::-1]

    def column_header(self, page: int, line: int, cell: int) -> str:
        """Header text of the column the cell sits in, or "" outside a table."""
        seg, k = self.segment(page, line, cell)
        li = self.lines.get((page, seg), LineInfo())
        if li.table is None or k >= len(li.columns) or li.columns[k] is None:
            return ""
        return self.tables[li.table].columns[li.columns[k]].header


def _size(c: Cell) -> float:
    # OCR gives no font size: cap height of a line box is ~0.7 of the point size
    return c.size or round((c.bbox[3] - c.bbox[1]) / 0.72, 1)


def _line_size(ln: Line) -> float:
    return max(_size(c) for c in ln.cells)


def _has_figure(text: str) -> bool:
    return any(n.value is not None for n in find_numbers(text))


def _figure_cell(text: str) -> bool:
    """A cell that is a number (amount, rate, date) or a printed nil ("—", "-") rather than words."""
    t = text.strip()
    return t in ("-", "–", "—", "n/a", "n.a.") or (_has_figure(t) and len(_WORD.findall(t)) <= 1)


def _page_label(text: str) -> bool:
    """ "Annual Report 2024 61", "SMFG | 2011 | 169", "12 Notes to the accounts": a short running label
    that starts or ends with the page number (a year is not a page number)."""
    words = text.split()
    ends = [w for w in (words[:1] + words[-1:]) if w.isdigit() and len(w) <= 3]
    return 2 <= len(words) <= 8 and bool(ends)


def _norm(text: str) -> str:
    return _DIGITS.sub("#", text.lower()).strip()


def _body_size(pages: list[PageInfo]) -> float:
    weights: dict[float, int] = {}
    for p in pages:
        for ln in p.lines:
            for c in ln.cells:
                s = round(_size(c) * 2) / 2
                weights[s] = weights.get(s, 0) + len(c.text)
    return max(weights, key=weights.get) if weights else 10.0


# ---------------------------------------------------------------------------- regions


def _regions(pages: list[PageInfo], body: float) -> dict[tuple[int, int], str]:
    """Running heads and footers: text repeated in the top or bottom band of most pages, a page number,
    or the small print below (above) the widest gap that cuts the band off from the body."""
    seen: dict[tuple[str, str], int] = {}
    banded: list[tuple[PageInfo, int, str]] = []
    for p in pages:
        for i, ln in enumerate(p.lines):
            top, bottom = ln.bbox[1], ln.bbox[3]
            band = (
                "header" if bottom <= p.height * BAND else "footer" if top >= p.height * (1 - BAND) else None
            )
            if band:
                key = (band, _norm(ln.text))
                seen[key] = seen.get(key, 0) + 1
                banded.append((p, i, band))
    need = max(2, (len(pages) + 1) // 2)
    out: dict[tuple[int, int], str] = {}
    for p, i, band in banded:
        ln = p.lines[i]
        repeated = len(pages) > 1 and seen[(band, _norm(ln.text))] >= need
        edge = ln.bbox[3] <= p.height * EDGE or ln.bbox[1] >= p.height * (1 - EDGE)
        if (
            repeated
            or _PAGE_NO.match(ln.text)
            or _page_label(ln.text)
            or (edge and _line_size(ln) <= body * 1.15)
        ):
            out[(p.number, i)] = band
    # a page number set a little higher than the band ("- 107 -" above a wide bottom margin)
    for p in pages:
        for i, ln in enumerate(p.lines):
            if (
                ln.bbox[1] >= p.height * (1 - 2 * BAND)
                and (p.number, i) not in out
                and _PAGE_NO.match(ln.text)
            ):
                below = [x for x in p.lines if x.bbox[1] > ln.bbox[3]]
                if all(_line_size(x) < _line_size(ln) for x in below):
                    out[(p.number, i)] = "footer"
    for p in pages:
        for i in _cut_off(p, body, "header") | _cut_off(p, body, "footer"):
            out[(p.number, i)] = "header" if p.lines[i].bbox[3] <= p.height * BAND else "footer"
    return out


def _cut_off(p: PageInfo, body: float, band: str) -> set[int]:
    """Lines of the band beyond the first wide gap seen from the body: a footer block under the text, a
    running head above it. Large type is a title, never a running head."""
    gaps = [
        b.bbox[1] - a.bbox[3] for a, b in zip(p.lines, p.lines[1:], strict=False) if b.bbox[1] > a.bbox[3]
    ]
    wide = max(3 * (median(gaps) if gaps else 4.0), 12.0)
    order = sorted(range(len(p.lines)), key=lambda i: p.lines[i].bbox[1], reverse=band == "header")
    for i in order:
        ln = p.lines[i]
        inside = ln.bbox[3] <= p.height * BAND if band == "header" else ln.bbox[1] >= p.height * (1 - BAND)
        if not inside:
            continue
        if band == "footer":
            gap = ln.bbox[1] - max(
                (x.bbox[3] for x in p.lines if x.bbox[3] <= ln.bbox[1] + 1 and x is not ln), default=0.0
            )
        else:
            gap = (
                min(
                    (x.bbox[1] for x in p.lines if x.bbox[1] >= ln.bbox[3] - 1 and x is not ln),
                    default=p.height,
                )
                - ln.bbox[3]
            )
        if gap > wide:
            rest = order[order.index(i) :]
            return {k for k in rest if _line_size(p.lines[k]) <= body * 1.15}
    return set()


# ---------------------------------------------------------------------------- tables


_LEADER = re.compile(r"(?:\s?[.·…_]){4,}\s*$")
_SYMBOL_ONLY = re.compile(r"^[\W_]*(?:CHF|EUR|USD|GBP|Fr\.)?[\W_]*$", re.I)


def _span(c: Cell) -> tuple[float, float] | None:
    """The x range a cell really fills: leader dots ("Total sales.........") are trimmed, a lone currency
    sign or bracket is left out, so neither bridges the gap between two columns."""
    text = c.text.strip()
    if _SYMBOL_ONLY.match(text) and not re.search(r"[-–—]", text):
        return None
    m = _LEADER.search(text)
    if not m:
        return c.bbox[0], c.bbox[2]
    kept = max(1, m.start()) / max(1, len(text))
    return c.bbox[0], c.bbox[0] + (c.bbox[2] - c.bbox[0]) * kept


def _columns(lines: list[Line]) -> list[Column]:
    """Whitespace columns by vote: an x position is a gutter when few rows (at most one in six) have a
    cell over it, so a title or a long label that straddles two columns does not merge them."""
    spans = [s for ln in lines for c in ln.cells if (s := _span(c))]
    if not spans:
        return []
    lo, hi = int(min(a for a, _ in spans)), int(max(b for _, b in spans)) + 1
    cover = [0] * (hi - lo + 1)
    for a, b in spans:
        for x in range(int(a) - lo, int(b) - lo + 1):
            cover[x] += 1
    limit = max(1, len(lines) // 6)
    cols: list[Column] = []
    start = None
    gap = 0
    for x, n in enumerate(cover):
        if n > limit:
            if start is None:
                start = x
            elif gap >= COL_GAP * 0.6:
                cols.append(Column(lo + start, lo + x - gap))
                start = x
            gap = 0
        elif start is not None:
            gap += 1
    if start is not None:
        cols.append(Column(lo + start, lo + len(cover) - 1 - gap))
    return cols


def _col_of(c: Cell, cols: list[Column]) -> int | None:
    best, overlap = None, 0.0
    for j, col in enumerate(cols):
        ov = min(c.bbox[2], col.x1) - max(c.bbox[0], col.x0)
        if ov > overlap:
            best, overlap = j, ov
    return best


def _figure_columns(lines: list[Line], cols: list[Column]) -> list[int]:
    """Columns after the first where most filled cells are figures: what makes a table a table. Two
    columns of prose, a list of names and titles, an address block have none."""
    filled: dict[int, int] = {}
    figures: dict[int, int] = {}
    for ln in lines:
        for c in ln.cells:
            j = _col_of(c, cols)
            if j:
                filled[j] = filled.get(j, 0) + 1
                figures[j] = figures.get(j, 0) + _figure_cell(c.text)
    return [j for j in sorted(filled) if figures[j] >= 2 and figures[j] * 2 >= filled[j]]


def _extent(lines: list[Line], cols: list[Column], figs: list[int]) -> list[Column]:
    """The table's own columns: up to the last figure column. Columns beyond it that hold prose are the
    next column of the page (multi-column layout), not part of the table."""
    keep = cols[: figs[-1] + 1]
    for col in cols[figs[-1] + 1 :]:
        words = [len(c.text.split()) for ln in lines for c in ln.cells if _col_of(c, cols) == cols.index(col)]
        if not words or median(words) > 3:
            break
        keep.append(col)
    return keep


def _blocks(p: PageInfo, skip: set[int]) -> list[list[int]]:
    """Runs of lines that may form a table: multi-cell lines, with at most two single-cell lines between
    them (wrapped labels, group headings) and no wide vertical gap."""
    out: list[list[int]] = []
    cur: list[int] = []
    singles = 0
    heights = [ln.bbox[3] - ln.bbox[1] for ln in p.lines] or [10.0]
    gap_max = 2.6 * median(heights)
    for i, ln in enumerate(p.lines):
        if i in skip:
            continue
        prev = p.lines[cur[-1]] if cur else None
        # in reading order the next block may start higher up or in another page column: not the same run
        near = prev is None or (
            -2 <= ln.bbox[1] - prev.bbox[1]
            and ln.bbox[1] - prev.bbox[3] <= gap_max
            and min(ln.bbox[2], prev.bbox[2]) > max(ln.bbox[0], prev.bbox[0])
        )
        if not near:
            out.append(cur)
            cur, singles = [], 0
        if len(ln.cells) >= 2:
            cur.append(i)
            singles = 0
        elif cur and singles < 2:
            cur.append(i)
            singles += 1
        else:
            if cur:
                out.append(cur)
            cur, singles = [], 0
    if cur:
        out.append(cur)
    # trailing single-cell lines belong after the table, not in it
    trimmed = []
    for b in out:
        while b and len(p.lines[b[-1]].cells) < 2:
            b = b[:-1]
        if b:
            trimmed.append(b)
    return trimmed


def _header_rows(p: PageInfo, block: list[int]) -> list[int]:
    """Text-only rows at the top of the block, plus text-only aligned lines just above it."""
    heads = []
    for i in block:
        ln = p.lines[i]
        if any(_figure_cell(c.text) and not _year_like(c.text) for c in ln.cells):
            break
        heads.append(i)
    if len(heads) == len(block):  # no figure anywhere: a text grid, keep only the first row as header
        heads = block[:1]
    # a one-cell line right above the first figure row, under column labels, opens a group of rows
    while (
        len(heads) > 1
        and len(p.lines[heads[-1]].cells) == 1
        and any(len(p.lines[h].cells) > 1 for h in heads[:-1])
    ):
        heads.pop()
    return heads


def _year_like(text: str) -> bool:
    """Column heads are often years or dates ("2025", "31.12.2025"): text, not figures, for the header."""
    return bool(re.fullmatch(r"\W*(?:19|20)\d\d\W*|\W*\d{1,2}[./]\d{1,2}[./](?:19|20)?\d\d\W*", text.strip()))


def _rows(p: PageInfo, block: list[int], cols: list[Column], heads: list[int]) -> list[Row]:
    rows: list[Row] = []
    left = min(p.lines[i].cells[0].bbox[0] for i in block)
    for i in block:
        ln = p.lines[i]
        cells: dict[int, str] = {}
        for c in ln.cells:
            j = _col_of(c, cols)
            if j is not None:
                cells[j] = f"{cells[j]} {c.text}".strip() if j in cells else c.text
        kind = "header" if i in heads else "data"
        first = ln.cells[0].text
        if kind == "data":
            if TOTAL.match(first):
                kind = "total"
            elif len(ln.cells) == 1 and not _has_figure(first):
                kind = "group"
        rows.append(Row(p.number, i, cells, kind, indent=round(ln.cells[0].bbox[0] - left, 1)))
    _parents(rows, [p.lines[r.line] for r in rows])
    return rows


def _parents(rows: list[Row], lines: list[Line]) -> None:
    """Parent of each row: the nearest open row above that is less indented, or the group heading above.
    A total row belongs to the group it closes. A wrapped label (one text cell, same indent, right under a
    data row, not set in bold) continues that row rather than starting a group."""
    stack: list[int] = []  # open rows that can still take children, indent increasing

    def ancestor(s: int, r: Row) -> bool:
        up = rows[s]
        if up.kind == "group":
            return up.indent <= r.indent + ALIGN / 2 and (
                r.kind != "group" or up.indent < r.indent - ALIGN / 2
            )
        return up.indent < r.indent - ALIGN / 2

    for k, r in enumerate(rows):
        if r.kind == "header":
            continue
        prev = rows[k - 1] if k else None
        if (
            r.kind == "group"
            and prev is not None
            and prev.kind in ("data", "continuation")
            and abs(r.indent - prev.indent) < ALIGN
            and (not lines[k].cells[0].bold or lines[k - 1].cells[0].bold)
        ):
            r.kind = "continuation"
            r.parent = k - 1 if prev.kind == "data" else prev.parent
            continue
        while stack and not ancestor(stack[-1], r):
            stack.pop()
        r.parent = stack[-1] if stack else None
        if r.kind == "total":
            if stack and rows[stack[-1]].kind == "group":
                stack.pop()
        else:
            stack.append(k)


def _tables(p: PageInfo, skip: set[int], first_id: int) -> list[Table]:
    tables = []
    for block in _blocks(p, skip):
        heads = _header_rows(p, block)
        # columns from the data rows only: long header cells often straddle two columns
        data = [p.lines[i] for i in block if i not in heads and len(p.lines[i].cells) >= 2]
        if len(data) < 2:
            continue
        cols = _columns(data)
        figs = _figure_columns(data, cols)
        if len(cols) < 2 or not figs:
            continue
        cols = _extent(data, cols, figs)
        x1 = cols[-1].x1 + COL_GAP
        # lines of the block that sit wholly right of the table belong to the page's next column
        block = [i for i in block if p.lines[i].cells[0].bbox[0] < x1]
        # text-only aligned lines right above the block are its header too
        above = block[0] - 1
        while above >= 0 and above not in skip and len(heads) < 4:
            ln = p.lines[above]
            gap = p.lines[block[0]].bbox[1] - ln.bbox[3]
            hits = {_col_of(c, cols) for c in ln.cells} - {None}
            figure = any(_figure_cell(c.text) and not _year_like(c.text) for c in ln.cells)
            if gap > 30 or len(hits) < 2 or figure:
                break
            block.insert(0, above)
            heads.insert(0, above)
            above -= 1
        rows = _rows(p, block, cols, heads)
        for j, col in enumerate(cols):
            col.header = " ".join(r.cells[j] for r in rows if r.kind == "header" and j in r.cells)
        tables.append(Table(first_id + len(tables), p.number, cols, rows))
    return tables


def _join_pages(tables: list[Table], pages: list[PageInfo]) -> None:
    """A table that ends at the bottom of a page and one that opens the next page with the same column
    edges are one table; the second inherits the column headers when it repeats none."""
    by_page: dict[int, list[Table]] = {}
    for t in tables:
        by_page.setdefault(t.page, []).append(t)
    for p in pages:
        here, nxt = by_page.get(p.number), by_page.get(p.number + 1)
        if not here or not nxt:
            continue
        a, b = here[-1], nxt[0]
        if len(a.columns) != len(b.columns):
            continue
        pairs = zip(a.columns, b.columns, strict=True)
        if all(abs(x.x1 - y.x1) <= 2 * ALIGN or abs(x.x0 - y.x0) <= 2 * ALIGN for x, y in pairs):
            a.continues = b.id
            for x, y in zip(a.columns, b.columns, strict=True):
                y.header = y.header or x.header


# ---------------------------------------------------------------------------- headings


_SPACED = re.compile(r"\b(?:[^\W\d_] ){2,}[^\W\d_]\b")
_ENUM = re.compile(r"^\(?(?:\d{1,2}|[a-z]|[ivx]{1,4})[.)]?$", re.I)


def _heading_style(ln: Line, body: float) -> tuple[float, bool, bool] | None:
    """(size, bold, capitals) when the line looks like a heading, else None. Letter-spaced capitals
    ("N O T E S") are read as words; an enumerator in its own cell ("(a)", "9") opens the heading."""
    text = _SPACED.sub(lambda m: m.group(0).replace(" ", ""), ln.text.strip())
    words = text.split()
    letters = [ch for ch in text if ch.isalpha()]
    bold_line = all(c.bold for c in ln.cells)
    if not letters or len(words) > (18 if bold_line else 14) or len(text) > 160:
        return None
    if text.endswith((",", ";")) or (text[0].islower() and not _NUMBERING.match(text)):
        return None
    numbered = _NUMBERING.match(text) or (len(ln.cells) > 1 and _ENUM.match(ln.cells[0].text.strip()))
    styled = all(c.bold for c in ln.cells) or text.upper() == text
    if len(ln.cells) > 1 and not (numbered or (styled and len(words) <= 8)):
        return None
    body_text = text[numbered.end() - 1 :] if numbered else text
    if _has_figure(body_text) and not _year_like(body_text.split()[-1]):
        return None
    size = _line_size(ln)
    bold = all(c.bold for c in ln.cells)
    caps = sum(ch.isupper() for ch in letters) >= 0.9 * len(letters) and len(letters) >= 4
    bigger = size >= body * 1.15
    if (
        bigger
        or (bold and (numbered or len(words) <= 10))
        or (caps and len(words) <= 10)
        or (numbered and len(words) <= 8 and text.rstrip()[-1:] not in ".:")
    ):
        return round(size * 2) / 2, bold, caps
    return None


def _sections(
    pages: list[PageInfo],
    regions: dict[tuple[int, int], str],
    in_table: set[tuple[int, int]],
    body: float,
    seen: dict[tuple[int, int], tuple[str, int]] | None = None,
) -> tuple[list[Section], dict[tuple[int, int], int]]:
    """Heading lines, joined when a heading wraps onto the next line in the same type, then nested by
    numbering depth ("3.2" under "3") or, without numbering, by type rank (bigger, then bold, then caps)."""
    found: list[list] = []  # [page, first line, text, style, depth, [line indexes]]
    for p in pages:
        prev: list | None = None
        for i, ln in enumerate(p.lines):
            if (
                regions.get((p.number, i), "body") != "body"
                or (p.number, i) in in_table
                or not _on_page(ln, p)
            ):
                prev = None
                continue
            style = _heading_style(ln, body)
            if seen is not None and (p.number, i) in seen:
                # the vision model drew this page: a heading is what it boxed as one, nothing else
                kind, box = seen[(p.number, i)]
                if kind not in HEADING_KINDS:
                    prev = None
                    continue
                style = style or _style(ln)
                if prev is not None and prev[5][-1] == i - 1 and prev[6] == box:
                    prev[2] += " " + ln.text.strip()
                    prev[5].append(i)
                    continue
                m = _NUMBERING.match(ln.text)
                depth = m.group("num").count(".") + 1 if m and m.group("num") else None
                prev = [p.number, i, ln.text.strip(), style, depth, [i], box]
                found.append(prev)
                continue
            if prev is not None and prev[5][-1] == i - 1 and _wraps(p.lines[i - 1], ln, prev[3]):
                prev[2] += " " + ln.text.strip()
                prev[5].append(i)
                continue
            if style:
                m = _NUMBERING.match(ln.text)
                depth = m.group("num").count(".") + 1 if m and m.group("num") else None
                prev = [p.number, i, ln.text.strip(), style, depth, [i], None]
                found.append(prev)
            else:
                prev = None
    # a plain numbered style used on many lines is a numbered list, not headings
    count: dict[tuple[float, bool, bool], int] = {}
    for f in found:
        count[f[3]] = count.get(f[3], 0) + 1
    total_lines = sum(len(p.lines) for p in pages)
    plain = {
        st for st in count if not st[1] and not st[2] and st[0] < body * 1.15 and count[st] * 4 >= total_lines
    }
    found = [f for f in found if f[3] not in plain]
    styles = sorted({f[3] for f in found}, key=lambda st: (-st[0], not st[1], not st[2]))
    rank = {st: k + 1 for k, st in enumerate(styles)}
    sections: list[Section] = []
    heads: dict[tuple[int, int], int] = {}
    stack: list[int] = []
    for page, i, text, style, depth, members, _box in found:
        level = depth if depth is not None else rank[style]
        while stack and sections[stack[-1]].level >= level:
            stack.pop()
        sec = Section(len(sections), text, level, page, i, stack[-1] if stack else None)
        sections.append(sec)
        for k in members:
            heads[(page, k)] = sec.id
        stack.append(sec.id)
    return sections, heads


def _on_page(ln: Line, p: PageInfo) -> bool:
    """Text placed outside the page box (art boards, clipped map labels) is not part of the page."""
    x0, y0, x1, y1 = ln.bbox
    return x0 >= -2 and y0 >= -2 and x1 <= p.width + 2 and y1 <= p.height + 2


def _wraps(above: Line, ln: Line, style: tuple[float, bool, bool]) -> bool:
    """The line carries on the heading above: same size and weight, set tight under it, no figure."""
    size, bold, _ = style
    tight = ln.bbox[1] - above.bbox[3] <= 0.6 * (above.bbox[3] - above.bbox[1]) + 1
    same = abs(round(_line_size(ln) * 2) / 2 - size) < 0.6 and all(c.bold for c in ln.cells) == bold
    return (
        tight
        and same
        and bold
        and len(ln.cells) == 1
        and len(ln.text.split()) <= 18
        and not _has_figure(ln.text)
    )


# ---------------------------------------------------------------------------- page blocks


def _segments(p: PageInfo) -> list[tuple[int, int, int]]:
    """Cut the page into blocks (recursive X-Y cut on the cells) and list its line segments in reading
    order: (line index, first cell, end cell). A vertical cut is kept only between page columns, never
    between the columns of a table: both sides must be prose, or their rows must not line up."""
    items = [(i, k) for i, ln in enumerate(p.lines) for k in range(len(ln.cells))]
    heights = sorted(ln.bbox[3] - ln.bbox[1] for ln in p.lines) or [10.0]
    unit = heights[len(heights) // 2]
    order: list[tuple[int, int, int]] = []
    for block in _cut(p, items, unit, depth=0):
        by_line: dict[int, list[int]] = {}
        for i, k in block:
            by_line.setdefault(i, []).append(k)
        for i in sorted(by_line, key=lambda i: p.lines[i].bbox[1]):
            ks = sorted(by_line[i])
            # a line's cells inside one block are contiguous: cells sort by x and the cut is vertical
            order.append((i, ks[0], ks[-1] + 1))
    return order


def _box(p: PageInfo, it: tuple[int, int]) -> tuple[float, float, float, float]:
    return p.lines[it[0]].cells[it[1]].bbox


def _cut(p: PageInfo, items: list[tuple[int, int]], unit: float, depth: int) -> list[list[tuple[int, int]]]:
    if len(items) < 2 or depth > 12:
        return [items]
    # bands: full-width horizontal gaps wider than a blank line
    items = sorted(items, key=lambda it: _box(p, it)[1])
    bands: list[list[tuple[int, int]]] = [[items[0]]]
    bottom = _box(p, items[0])[3]
    for it in items[1:]:
        top, bot = _box(p, it)[1], _box(p, it)[3]
        if top - bottom > unit * 1.2:
            bands.append([])
        bands[-1].append(it)
        bottom = max(bottom, bot)
    out: list[list[tuple[int, int]]] = []
    for band in bands:
        parts = _vertical(p, band, unit)
        if parts is None:
            out.append(band)
        else:
            for part in parts:
                out.extend(_cut(p, part, unit, depth + 1))
    return out


def _vertical(p: PageInfo, band: list[tuple[int, int]], unit: float) -> list[list[tuple[int, int]]] | None:
    """Split a band at its widest vertical gap when that gap separates page columns."""
    spans = sorted((_box(p, it)[0], _box(p, it)[2]) for it in band)
    best, reach = None, spans[0][1]
    for x0, x1 in spans[1:]:
        if x0 - reach >= 9 and (best is None or x0 - reach > best[1] - best[0]):
            best = (reach, x0)
        reach = max(reach, x1)
    if best is None:
        return None
    edge = (best[0] + best[1]) / 2
    left = [it for it in band if _box(p, it)[2] <= edge]
    right = [it for it in band if _box(p, it)[0] >= edge]
    rows_l = {it[0] for it in left}
    rows_r = {it[0] for it in right}
    if len(rows_l) < 2 or len(rows_r) < 2:
        return None

    def words(side: list[tuple[int, int]]) -> float:
        return median(len(p.lines[i].cells[k].text.split()) for i, k in side)

    def labelled(side: list[tuple[int, int]]) -> bool:
        """Most rows of the side open with words, as a block of its own does; the figure columns of a
        table, right of its labels, open with numbers."""
        first: dict[int, int] = {}
        for i, k in side:
            first[i] = min(first.get(i, k), k)
        texts = [p.lines[i].cells[k].text for i, k in first.items()]
        return sum(1 for t in texts if not _figure_cell(t) and len(t.split()) >= 2) * 2 >= len(texts)

    prose = words(left) >= 4 and words(right) >= 4
    shared = len(rows_l & rows_r) / min(len(rows_l), len(rows_r))
    beside = words(left) >= 4 and labelled(right)
    if prose or shared < 0.5 or beside:
        return [left, right]
    return None


# ---------------------------------------------------------------------------- vision regions

HEADING_KINDS = ("section_header", "title")
TABLE_KINDS = ("table", "document_index")
RUNNING_KINDS = {"page_header": "header", "page_footer": "footer"}


def _style(ln: Line) -> tuple[float, bool, bool]:
    letters = [ch for ch in ln.text if ch.isalpha()]
    caps = bool(letters) and sum(ch.isupper() for ch in letters) >= 0.9 * len(letters)
    return round(_line_size(ln) * 2) / 2, all(c.bold for c in ln.cells), caps


def _seen(pages: list[PageInfo], regions: dict[int, list]) -> dict[tuple[int, int], tuple[str, int]]:
    """Kind and box number of the smallest model box holding each segment's centre ("text" when none)."""
    out: dict[tuple[int, int], tuple[str, int]] = {}
    for p in pages:
        boxes = regions.get(p.number)
        if boxes is None:
            continue
        for i, ln in enumerate(p.lines):
            x0, y0, x1, y1 = ln.bbox
            cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
            best, area = ("text", -1), float("inf")
            for k, r in enumerate(boxes):
                a, b, c, d = r.bbox
                if a <= cx <= c and b <= cy <= d and (c - a) * (d - b) < area:
                    best, area = (r.kind, k), (c - a) * (d - b)
            out[(p.number, i)] = best
    return out


def _vision_tables(
    p: PageInfo, seen: dict[tuple[int, int], tuple[str, int]], skip: set[int], first_id: int
) -> list[Table]:
    """One table per table box the model drew; geometry reads its columns, header and row parents. Text
    grids count: the model saw the table, so no figure column is required."""
    boxes: dict[int, list[int]] = {}
    for i in range(len(p.lines)):
        kind, box = seen.get((p.number, i), ("text", -1))
        if kind in TABLE_KINDS and i not in skip:
            boxes.setdefault(box, []).append(i)
    tables = []
    for block in sorted(boxes.values(), key=lambda b: (p.lines[b[0]].bbox[1], p.lines[b[0]].bbox[0])):
        block.sort(key=lambda i: (p.lines[i].bbox[1], p.lines[i].bbox[0]))
        heads = _header_rows(p, block) if len(block) > 1 else []
        body_lines = [p.lines[i] for i in block if i not in heads] or [p.lines[i] for i in block]
        cols = _columns(body_lines) or [
            Column(min(ln.bbox[0] for ln in body_lines), max(ln.bbox[2] for ln in body_lines))
        ]
        rows = _rows(p, block, cols, heads)
        for j, col in enumerate(cols):
            col.header = " ".join(r.cells[j] for r in rows if r.kind == "header" and j in r.cells)
        tables.append(Table(first_id + len(tables), p.number, cols, rows))
    return tables


# ---------------------------------------------------------------------------- build


def build(pages: list[PageInfo], regions: dict[int, list] | None = None) -> DocStructure:
    """Blocks and reading order, then regions, tables (not headings), then the section tree. With
    ``regions`` (page number -> ``regions.Region`` boxes from the vision model, SC-5.40) running heads,
    headings and tables on those pages come from the model's boxes; geometry does the rest."""
    origin: dict[tuple[int, int], tuple[int, int, int]] = {}
    virtual: list[PageInfo] = []
    for p in pages:
        lines: list[Line] = []
        for i, a, b in _segments(p):
            src = p.lines[i]
            origin[(p.number, len(lines))] = (i, a, b)
            lines.append(Line(src.page, src.cells[a:b], src.engine, src.confidence))
        virtual.append(PageInfo(p.number, p.width, p.height, p.engine, lines))
    pages = virtual
    body = _body_size(pages)
    seen = _seen(pages, regions) if regions else None
    found = _regions(pages, body)
    if seen:
        by_number = {p.number: p for p in pages}
        for (page, i), (kind, _box) in seen.items():
            if kind in RUNNING_KINDS:
                found[(page, i)] = RUNNING_KINDS[kind]
            elif not _PAGE_NO.match(by_number[page].lines[i].text):
                found.pop((page, i), None)
    tables: list[Table] = []
    for p in pages:
        skip = {i for i in range(len(p.lines)) if found.get((p.number, i), "body") != "body"}
        if seen and regions is not None and p.number in regions:
            tables.extend(_vision_tables(p, seen, skip, len(tables)))
        else:
            tables.extend(_tables(p, skip, len(tables)))
    _join_pages(tables, pages)
    where = {(r.page, r.line): (t.id, k) for t in tables for k, r in enumerate(t.rows)}
    sections, heads = _sections(pages, found, set(where), body, seen)
    infos: dict[tuple[int, int], LineInfo] = {}
    current: int | None = None
    for p in pages:
        for i, ln in enumerate(p.lines):
            key = (p.number, i)
            info = LineInfo(region=found.get(key, "body"))
            if key in heads:
                info.heading = heads[key]
                current = heads[key]
                info.section = sections[current].parent
            elif info.region == "body":
                info.section = current
            if key in where:
                t, k = where[key]
                info.table, info.row = t, k
                info.columns = [_col_of(c, tables[t].columns) for c in ln.cells]
            infos[key] = info
    return DocStructure(sections, tables, infos, origin)
