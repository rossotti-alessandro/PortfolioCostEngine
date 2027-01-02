"""Holdings tables read with columns a person has named (SC-5.80).

``holdings.read_page`` takes a row only when the page's own figures prove it. Where they cannot (no price is
printed, the titles are unknown), a person says once which column is which. ``find_columns`` offers the
columns of a page to choose from, ``read_rows`` reads the rows with the chosen ones, and ``confirmed`` finds
the same table on another page or file, so the choice can be used again.

``guess_columns`` offers the roles a model learned from labelled pages (``columnmodel``). Without a person,
``learned_rows`` takes from that guess only the rows their own figures prove.

A row read this way carries the proof ``confirmed`` unless its own figures prove it: a person named the
columns, nobody checked the row.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from statistics import median
from typing import Literal

from pydantic import BaseModel

from ..finance.isin import ISIN_RE, is_valid_isin
from . import columnmodel
from . import holdings as h
from .layout import Cell, Line, PageInfo

Role = Literal["name", "quantity", "price", "value", "code", "currency", "ignore"]
GAP = 2.5  # white space between two columns, in points
SHIFT = 12.0  # how far a column may stand from where it was confirmed
ALIGNED = 1.5  # figures of one column end, or start, at the same place
TABLE_ROWS = 3
NAME_HEIGHT = 60.0  # lines of a name between the titles and the first figures
LIST_ROWS = 15  # rows that only add up to a total: fewer may be asset classes
_NAMED = re.compile(r"[^\W\d_]{2}|[A-Z]&[A-Z]")  # also "M&G"
_ENDS_TOTAL = re.compile(r"\b(?:sub[- ]?)?totals?$", re.I)  # "Security Type Sub-Total"
_NO_HOLDING = re.compile(
    r"working capital$|net current assets$|accrued (?:income|interest)$|(?:dividend |interest )?accruals?$|"
    r"(?:partecipazioni|azioni|obbligazioni|fondi|titoli di (?:stato|debito(?: \w+)?)|polizze(?: \w+){0,2})$|"
    r"(?:equit(?:y|ies)|bonds?|funds?|aktien|obligationen|anleihen|fonds|actions|obligations)$",
    re.I,
)  # but part of a total
# money on its way to or from the client, beside the holdings: "Receivable for investments sold"
OWED = re.compile(
    r"(?:(?:interest|dividends?|income|accounts?|trades?|tax(?:es)?|other) )*(?:receivables?|payables?)"
    r"(?: for (?:investments?|securities|units)\b.*| \(?net\)?)?$",
    re.I,
)
NOT_A_HOLDING = re.compile(
    r"(?:(?:dividend|interest|income)\b.*)?\bon [\d.,]+ (?:shs|shares|units)\b|"  # what a holding paid
    r"(?:purchased|sold) [\d.,]+ (?:shs|shares|units)\b|"  # a trade
    r"(?:corta|lunga|short|long)$",  # the side of a currency hedge
    re.I,
)
SHORT_LIST = 5  # rows that are enough right after a list proven by its total
SIDE_ROWS = 5  # rows that must print two equal sets of cells before they are two tables
SAME_PLACE = 8.0  # how far a cell of the second table may stand from its place in the first
OVERHANG = 4.0  # names of the second table may start a little left of its rows
SAMPLES = 3
SAME_TITLE = 0.5  # share of common words from which two titles are one
FIGURES = ("quantity", "price", "value")
NEAR = 2  # a row printed over several lines: both readers may start it on another line
_TWO_FIGURES = re.compile(r"%|\d\s+(?!\d{3}(?:\D|$))\d")  # "160 56,890 € 39,78%", never "1 234 567.00"


class Column(BaseModel):
    """One column of a table: where it stands, its printed title and what a person says it holds."""

    x0: float
    x1: float
    title: str = ""
    role: Role = "ignore"
    samples: list[str] = []


class Layout(BaseModel):
    """The columns a person confirmed on one page. ``page``: its number, when the document being read is the
    one they were confirmed on; None for any other document."""

    columns: list[Column]
    page: int | None = None
    id: int | None = None  # of the stored row


_DAY = re.compile(r"^(?:as (?:of|at) )?[A-Z][a-z]{2,8}\.? \d{1,2}, \d{4}$", re.I)  # "May 31, 2026"


def _table(page: PageInfo) -> list[tuple[int, list[h.Word]]]:
    """The lines that are rows of a table: two figures or more that end or start where figures of other lines
    do. Text printed beside the table shares no such edge."""
    rows = [(i, h._words(ln)) for i, ln in enumerate(page.lines)]
    figures = {i: [w for w in ws if h._is_amount(w) and not h._DATE_ONLY.match(w.text)] for i, ws in rows}
    for i, ws in figures.items():
        if _DAY.search(page.lines[i].text) and len(page.lines[i].cells) == 1:
            figures[i] = []
        if all(h._YEAR_ONLY.match(w.text) for w in ws):  # "Book value 2020 | Market value 2020" is a title
            figures[i] = []
    edges = [(i, side, x) for i, ws in figures.items() for w in ws for side, x in ((0, w.x0), (1, w.x1))]

    def aligned(w: h.Word) -> bool:
        return any(
            len({i for i, s, x in edges if s == side and abs(x - at) <= ALIGNED}) >= TABLE_ROWS
            for side, at in ((0, w.x0), (1, w.x1))
        )

    coded = {i for i, ws in rows if any(is_valid_isin(w.text) for w in ws)}  # one figure is enough beside it
    return [(i, ws) for i, ws in rows if sum(map(aligned, figures[i])) >= (1 if i in coded else 2)]


def row_count(page: PageInfo) -> int:
    return len(_table(page))


def find_columns(page: PageInfo) -> list[Column]:
    """The columns of the table on a page, left to right: what stands between the white space that nearly all
    of its rows share."""
    rows = _table(page)
    if len(rows) < TABLE_ROWS:
        return []
    limit = max(1, len(rows) // 10)  # a few long names may run into the next column
    edges = sorted([(w.x0, 1) for _, ws in rows for w in ws] + [(w.x1, -1) for _, ws in rows for w in ws])
    spans: list[list[float]] = []
    depth = 0
    for x, step in edges:
        before, depth = depth, depth + step
        if before <= limit < depth:
            if spans and x - spans[-1][1] < GAP:
                spans[-1][1] = x
            else:
                spans.append([x, x])
        elif depth <= limit < before:
            spans[-1][1] = x
    out = [Column(x0=round(a, 1), x1=round(b, 1)) for a, b in spans if b - a > 1]
    first = page.lines[rows[0][0]].bbox[1]
    titles = [ln for ln in page.lines if first - 4 * h.TITLE_GAP <= ln.bbox[1] < first]
    for c in out:
        c.samples = [t for _, ws in rows if (t := _text(ws, out, c))][:SAMPLES]
        c.title = " ".join(t for ln in titles if (t := _text(h._words(ln), out, c)))[:80]
        coins = c.samples and all(h.CURRENCY.fullmatch(t) for t in c.samples)
        guess = "currency" if coins else h._role(c.title)
        if guess in ("quantity", "price", "value", "code", "currency") and guess not in {o.role for o in out}:
            c.role = guess
    names = (c for c in out if c.role == "ignore" and all(re.search(r"[^\W\d_]{3}", t) for t in c.samples))
    if first_name := next(names, None):
        first_name.role = "name"
    return out


def _guess(page: PageInfo, cols: list[Column]) -> dict[int, str] | None:
    """Column index -> role as the learned model sees it, or None when it sees no table of holdings."""
    rows = _table(page) if cols else []
    cells = [[_text(ws, cols, c) for c in cols] for _, ws in rows]
    return columnmodel.guess(page, cols, [i for i, _ in rows], cells) if rows else None


def guess_columns(page: PageInfo) -> list[Column]:
    """The columns of a page with the roles the learned model gives them; those of their titles when the
    model is off or takes the table for something else."""
    cols = find_columns(page)
    roles = _guess(page, cols)
    if roles is None:
        return _own_names(page, cols if any(c.role == "value" for c in cols) else _market_value(page, cols))
    cols = [c.model_copy(update={"role": roles.get(i, "ignore")}) for i, c in enumerate(cols)]
    cols = _by_product(page, _market_value(page, cols))
    return _own_names(page, _fuller_value(page, _latest_value(cols)))


def _by_product(page: PageInfo, cols: list[Column]) -> list[Column]:
    """``cols`` with the quantity and the price whose product is the value on the rows, and with that value
    where the model took a book value or none (SC-5.107). What a purchase cost is such a product too, so its
    title decides there."""
    value = next((i for i, c in enumerate(cols) if c.role == "value"), None)
    booked = value is not None and bool(_NOT_MARKET.search(cols[value].title))
    if value is not None and not booked and {"quantity", "price"} & {c.role for c in cols}:
        return cols
    rows = _table(page)
    found: Counter[tuple[int, ...]] = Counter()
    printed = {r.line: r for r in h._Page(page).rows}
    for i, _ in rows:
        trios = set()
        for trio in h._products(printed[i]):
            at = [next((k for k, c in enumerate(cols) if _in([n], cols, c)), -1) for n in trio]
            if -1 not in at and trio[0].amounts != trio[2].amounts:  # at a price of 1 it proves nothing
                trios.add(tuple(at))
        found.update(trios)
    held = [t for t, n in found.items() if n >= max(TABLE_ROWS, 0.7 * len(rows))]
    if value is not None and not booked:
        held = [t for t in held if t[2] == value]
    held = [t for t in held if not _NOT_MARKET.search(cols[t[2]].title)]
    held.sort(key=lambda t: -found[t])  # bought at par, the book value is the face value on many rows
    if not held or (len(held) > 1 and found[held[0]] == found[held[1]]):
        return cols
    for c in cols:
        if c.role in FIGURES:
            c.role = "ignore"
    for k, role in zip(held[0], FIGURES, strict=True):
        cols[k].role = role
    return cols


def _own_names(page: PageInfo, cols: list[Column]) -> list[Column]:
    """``cols`` without text under quantity or price ("Shares" may stand over the names), and with the names
    in the column that tells the rows apart where the model took their kind: "Agency Note"."""
    for c in cols:
        if c.role in ("quantity", "price") and c.samples and not re.search(r"\d", " ".join(c.samples)):
            c.role = "ignore" if any(o.role == "name" for o in cols) else "name"
    name = next((c for c in cols if c.role == "name"), None)
    if name is None:
        return cols

    def different(c: Column) -> int:
        return len({_text(ws, cols, c) for _, ws in _table(page)})

    others = [
        c
        for c in cols
        if c.role == "ignore"
        and h._NAMES.search(c.title)
        and not re.search(r"\b(?:type|class|sector)\b", c.title, re.I)
        and all(re.search(r"[^\W\d_]{3}", t) for t in c.samples)
    ]
    best = max(others, key=different, default=None)
    if best and different(best) >= 3 * different(name):
        name.role, best.role = "ignore", "name"
    return cols


def _fuller_value(page: PageInfo, cols: list[Column]) -> list[Column]:
    """``cols`` with the value in the first of two columns of the same title when the other one is empty on
    some rows: the share of one owner, "-" where it holds nothing."""
    value = next((c for c in cols if c.role == "value"), None)
    if value is None:
        return cols

    def given(c: Column) -> int:
        return sum(any(ch.isdigit() for ch in _text(ws, cols, c)) for _, ws in _table(page))

    for twin in cols:
        same = twin.title.casefold() == value.title.casefold() != ""
        if twin.role == "ignore" and same and twin.x1 < value.x0 and given(twin) > given(value):
            value.role, twin.role = "ignore", "value"
            break
    return cols


def _latest_value(cols: list[Column]) -> list[Column]:
    """``cols`` with the value in the later of two columns that differ in the year only: "Value at
    31/12/2025" beside "Value at 31/12/2024"."""
    value = next((c for c in cols if c.role == "value"), None)
    if value is None:
        return cols

    def untimed(c: Column) -> str:
        return re.sub(r"[\d\W]+", " ", c.title).strip().casefold()

    def year(c: Column) -> int:
        return max((int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", c.title)), default=0)

    twins = [c for c in cols if c.role == "ignore" and year(c) and untimed(c) == untimed(value) != ""]
    latest = max([value, *twins], key=year)
    if year(value) and latest is not value:
        value.role, latest.role = "ignore", "value"
    return cols


# titles of a list of payments and purchases, and those of a list of holdings that also gives a trade date
_CODE = re.compile(r"(?=.*\d)[0-9A-Z]{9}")  # a CUSIP, perhaps with a misread character
_BALANCES = re.compile(r"\bbalances by (?:\w+ )?(?:funds?|institutions?|accounts?|banks?)\b", re.I)
_MOVED = re.compile(
    r"\b(?:transaction|activity) type\b|\b(?:transaction|payment|trade|settlement) date\b|"
    r"\b(?:tipo|data) operazione\b|\bauflösung\b|"  # "Zugang | Auflösung": what reserves gained and lost
    r"(?<!/)\b(?:controparte|counterparty|contrepartie|gegenpartei)\b",  # of an open trade
    re.I,
)
# a row of a list of trades says so in a cell of its own, whatever the titles are
_TRADE = re.compile(
    r"(?:security |trade |open )?(?:purchases?|purchased|sales?|sell|sold|bought|buy)|acquist[oi]|vendit[ae]|"
    r"käufe?|verkäufe?|kauf|verkauf|achats?|ventes?|compra|venta",
    re.I,
)
TRADES = 3
WEIGHTS = 5  # rows whose values are the printed shares of one total
# what each security earned, or how each fund of an endowment went on: no list of what is held
_EARNED = re.compile(r"^interest (?:earnings|earned)$", re.I)
_SCHEDULE = re.compile(  # of a trustee's statement
    r"^schedule of (?:asset )?(?:acquisitions|dispositions|purchases|sales|income|reportable transactions)\b",
    re.I,
)
_ROLLED = re.compile(r"\bdisbursements\b", re.I)
# the holdings that raise a conflict of interest, once more: "Posizioni in conflitto di interesse"
_CONFLICTS = re.compile(r"\bconflitt[oi] d['i’] ?interess[ei]", re.I)
_GIVEN = re.compile(r"^(?:schedule \w+\W+)?(?:charitable )?(?:donations|grants)\b", re.I)
_HELD_TITLE = re.compile(r"\bunreali[sz]ed\b|\bvalue\b(?! date)", re.I)
_MOVED_PAR = re.compile(r"\b(?:purchases|sales|maturities)\b.*\bpar value|^par value", re.I)
_MARKET = re.compile(
    r"\b(?:market|fair) val(?:ue)?\b|\bvalue at market|\bmarktwert|\bkurswert|"
    r"\bvaleur (?:de marché|boursière)|\bcontrovalore|\bvalore di mercato",
    re.I,
)
_NOT_MARKET = re.compile(
    r"\bcost|\bbook|\bcapital|\bpurchase|\baverage|%|\baccrued|\bopening|\bprior|\bamor", re.I
)


def _mostly_cusips(texts: Sequence[str]) -> bool:
    """Whether most of ``texts`` are American security numbers; a scan may have misread some."""
    return 2 * sum(map(h.is_cusip, texts)) > len(texts)


def _cusips(page: PageInfo, cols: list[Column], c: Column) -> bool:
    texts = [_text(ws, cols, c) for _, ws in _table(page)]
    return _mostly_cusips([t for t in texts if t])


def _market_value(page: PageInfo, cols: list[Column]) -> list[Column]:
    """``cols`` with the value in the one column whose printed title says market value, where the model took
    the cost or the book value beside it; and the quantity under "Par Value" or the like."""
    rows = _table(page)
    if not rows:
        return cols
    texts = [c for c in cols if c.samples and all(re.search(r"[A-Z]{3}|[^\W\d_]{4}", t) for t in c.samples)]
    coded = next((c for c in cols if c.role in ("name", "ignore") and _cusips(page, cols, c)), None)
    if coded and not any(c.role == "code" for c in cols):  # a list that opens with the codes
        issuer = next((c for c in texts if c is not coded and c.role in ("name", "ignore")), None)
        if issuer:
            coded.role, issuer.role = "code", "name"
    lines = page.lines[max(0, rows[0][0] - 9) : rows[0][0]]
    above = [c for ln in lines for c in ln.cells if c.bbox[2] - c.bbox[0] < 150]  # no heading

    def title(c: Column) -> str:
        return " ".join(t.text for t in above if t.bbox[0] < c.x1 and c.x0 < t.bbox[2])

    given = {id(c): [t for t in c.samples if t.strip("-—– ")] for c in cols}  # "-": nothing held that day
    figures = [c for c in cols if (g := given[id(c)]) and all(h._is_amount(h.Word(t, 0, 0)) for t in g)]
    market = [c for c in figures if _MARKET.search(t := title(c)) and not _NOT_MARKET.search(t)]
    if len(market) != 1:
        return cols
    given_roles = [c.role for c in cols]
    before = len(_proven_rows(page, cols))
    for c in cols:
        if c.role == "value":
            c.role = "ignore"
    market[0].role = "value"
    held = [c for c in figures if c.role != "value" and h._role(title(c)) == "quantity"]
    if len(held) == 1:
        for c in cols:
            if c.role == "quantity":
                c.role = "ignore"
        held[0].role = "quantity"
    if len(_proven_rows(page, cols)) < before:  # the figures themselves say that the model was right
        for c, role in zip(cols, given_roles, strict=True):
            c.role = role
    return cols


def _bounds(columns: list[Column], c: Column) -> tuple[float, float]:
    """A column reaches halfway to its neighbours."""
    left = max((o.x1 for o in columns if o.x1 <= c.x0), default=c.x0 - 2 * SHIFT)
    right = min((o.x0 for o in columns if o.x0 >= c.x1), default=c.x1 + 2 * SHIFT)
    return (left + c.x0) / 2, (right + c.x1) / 2


def _in(words: list[h.Word], columns: list[Column], c: Column) -> list[h.Word]:
    a, b = _bounds(columns, c)
    return [w for w in words if a <= (w.x0 + w.x1) / 2 < b]


def _text(words: list[h.Word], columns: list[Column], c: Column) -> str:
    return " ".join(w.text for w in _in(words, columns, c)).strip()


def _title_words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{3,}", text.casefold()))


def _alike(a: str, b: str) -> float:
    """How much of two titles is the same: 1 for equal words, 0 for none."""
    x, y = _title_words(a), _title_words(b)
    return len(x & y) / len(x | y) if x and y else 0.0


def _by_titles(found: list[Column], columns: list[Column]) -> list[Column] | None:
    """``found``, the columns of a page, with the confirmed roles, when it prints the titles of every
    confirmed column of figures, in the same order from left to right. The title over the names often holds
    the name of the account or the asset class, so a part of it is enough."""
    used = [c for c in columns if c.role != "ignore"]
    at: dict[str, int] = {}
    for c in used:
        likes = [(_alike(f.title, c.title), -abs(f.x0 - c.x0), i) for i, f in enumerate(found)]
        like, _, i = max(likes, default=(0.0, 0.0, 0))
        if like >= (SAME_TITLE if c.role in FIGURES else 0.01):
            at[c.role] = i
        elif c.role in FIGURES:
            return None
    order = [at[c.role] for c in used if c.role in at]
    if not {"name", "code"} & set(at) or order != sorted(set(order)):
        return None
    roles = {i: role for role, i in at.items()}
    return [f.model_copy(update={"role": roles.get(i, "ignore")}) for i, f in enumerate(found)]


def _going_on(page: PageInfo, columns: list[Column]) -> list[Column] | None:
    """The confirmed columns as they stand, when the figures of this page end where theirs do."""
    figures = [c for c in columns if c.role in FIGURES]
    rows = [h._words(ln) for ln in page.lines if not h._TOTAL.match(ln.text)]

    def ends(ws: list[h.Word], c: Column) -> bool:
        return any(h._is_amount(w) and abs(w.x1 - c.x1) <= SHIFT for w in _in(ws, columns, c))

    valued = [ws for ws in rows if any(ends(ws, c) for c in figures if c.role == "value")]
    fits = [ws for ws in valued if all(ends(ws, c) for c in figures)]
    return columns if len(figures) >= 2 and fits and 2 * len(fits) >= len(valued) else None


def confirmed(page: PageInfo, layouts: Sequence[Layout]) -> Layout | None:
    """The columns of this page as a person confirmed them, here or on another page, or None when no layout
    is of its table. Another document must print the same titles; the next pages of the same one may go on
    without them."""
    if here := next((la for la in layouts if la.page == page.number), None):
        return here
    found = find_columns(page) if layouts else []
    for la in layouts:
        columns = _by_titles(found, la.columns)
        if columns or (la.page is not None and (columns := _going_on(page, la.columns))):
            return la.model_copy(update={"columns": columns})
    return None


def table_box(page: PageInfo) -> tuple[float, float] | None:
    """Top and bottom of the table on a page, from its first row to its last."""
    rows = [page.lines[i].bbox for i, _ in _table(page)]
    return (min(b[1] for b in rows), max(b[3] for b in rows)) if rows else None


def unread(page: PageInfo, read: int, elsewhere: bool = True) -> bool:
    """The page prints what looks like holdings, and fewer than half of its rows were read (``read``). Two
    titles that name holdings columns decide, or the learned model when it sees a quantity, a price or a
    code. Names and amounts alone are enough when the document gave no holding at all (``elsewhere``: another
    page did). Orders, bookings and lists of dates are left out."""
    rows = [ws for i, ws in _table(page) if not h._TOTAL.match(page.lines[i].text)]
    named = [ws for ws in rows if re.search(r"[^\W\d_]{3}", " ".join(w.text for w in ws))]
    dated = [ws for ws in rows if any(h._DATE_ONLY.match(w.text) for w in ws[:2])]
    if len(named) < TABLE_ROWS or 2 * read >= len(named) or 2 * len(dated) >= len(rows):
        return False
    found = find_columns(page)
    known = {c.role for c in found} & {"quantity", "price", "value", "code"}
    if h._MOVEMENTS.search(" ".join(c.title for c in found)):
        return False
    if len(known) >= 2:
        return True
    roles = set((_guess(page, found) or {}).values())
    return bool(roles & {"quantity", "price", "code"}) or ("name" in roles and not elsewhere)


def _codes(cells: Sequence[Cell]) -> list[int]:
    """The cells that begin with a valid ISIN."""
    return [j for j, c in enumerate(cells) if (m := ISIN_RE.match(c.text)) and is_valid_isin(m.group())]


def _two_lists(pairs: Sequence[tuple[int, list[Cell], list[Cell]]], least: int) -> bool:
    """Each column of the right half stands at its own distance from the left one, and both halves name
    products, so they are two lists and not one row with two texts."""
    for j in range(len(pairs[0][1])):
        ends = 2 if h._NUMBER.match(pairs[0][1][j].text) else 0
        apart = [b[j].bbox[ends] - a[j].bbox[ends] for _, a, b in pairs]
        usual = median(apart)
        if sum(abs(x - usual) <= SAME_PLACE for x in apart) < 0.9 * len(pairs):
            return False
    names = [half[0].text for _, *halves in pairs for half in halves]
    return len(pairs) >= least and len(set(names)) > 0.9 * len(names)


def side_by_side(page: PageInfo, lists: int = 0) -> tuple[PageInfo, list[int]] | None:
    """A page that prints two equal tables beside each other, as one with the right one under the left one,
    and the line of ``page`` each of its lines comes from. Equal: the same cells on most rows, all the same
    distance apart or with a product code in the same cell of both. ``lists``: also two lists of names and
    amounts with at least so many rows, which only their printed totals can prove."""
    rows: list[tuple[int, int]] = []
    for i, ln in enumerate(page.lines):
        kinds = "".join("n" if h._NUMBER.match(c.text) else "t" for c in ln.cells)
        if (m := re.fullmatch(r"(t+n+)(t+n+)", kinds)) and m.group(1) == m.group(2):
            rows.append((i, len(m.group(1))))
    wide = Counter(n for _, n in rows).most_common(1)
    if not wide or wide[0][1] < SIDE_ROWS:
        return None
    n = wide[0][0]
    pairs = [(i, page.lines[i].cells[:n], page.lines[i].cells[n:]) for i, k in rows if k == n]
    far = median(b[0].bbox[0] - a[0].bbox[0] for _, a, b in pairs)
    equal = [
        (i, b)
        for i, a, b in pairs
        if all(
            min(abs(y.bbox[e] - x.bbox[e] - far) for e in (0, 2)) <= SAME_PLACE
            for x, y in zip(a, b, strict=True)
        )
    ]
    shifts = [(0.0, far)]  # where a column of the second table stands and how far from its place in the first
    if len(equal) < max(SIDE_ROWS, 0.7 * len(pairs)):
        coded = [(i, b) for i, a, b in pairs if _codes(a) and _codes(a) == _codes(b)]
        if len(coded) < max(SIDE_ROWS, 0.7 * len(pairs)):
            if not (lists and _two_lists(pairs, lists)):
                return None
            coded = [(i, b) for i, _, b in pairs]
        equal = coded
        shifts = []
        for j in range(n):
            e = 2 if h._NUMBER.match(pairs[0][1][j].text) else 0  # figures end together, text begins together
            shifts.append(
                (
                    median(b[j].bbox[e] for _, _, b in pairs),
                    median(b[j].bbox[e] - a[j].bbox[e] for _, a, b in pairs),
                )
            )
    middle = min(b[0].bbox[0] for _, b in equal) - OVERHANG
    top = min(page.lines[i].bbox[1] for i, _ in equal)
    down = max(ln.bbox[3] for ln in page.lines) + 3 * h.TITLE_GAP

    def moved(c: Cell) -> Cell:
        edge = c.bbox[2 if h._NUMBER.match(c.text) else 0]
        across = min(shifts, key=lambda s: abs(s[0] - edge))[1]

        def at(b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
            return b[0] - across, b[1] + down, b[2] - across, b[3] + down

        return replace(c, bbox=at(c.bbox), words=[(o, at(b)) for o, b in c.words])

    def lower(c: Cell) -> Cell:
        def at(b: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
            return b[0], b[1] + 2 * down, b[2], b[3] + 2 * down

        return replace(c, bbox=at(c.bbox), words=[(o, at(b)) for o, b in c.words])

    last = max(i for i, _ in equal)
    under: list[tuple[int, Line]] = []  # what follows both, such as the total of the two
    left: list[tuple[int, Line]] = []
    right: list[tuple[int, Line]] = []
    for i, ln in enumerate(page.lines):
        beside = [c for c in ln.cells if c.bbox[0] >= middle] if ln.bbox[1] >= top - 1 else []
        rest = [c for c in ln.cells if c not in beside]
        if rest and not beside and i > last + (not any(h._NUMBER.match(c.text) for c in rest)):
            under.append((i, replace(ln, cells=[lower(c) for c in rest])))
        elif rest:
            left.append((i, replace(ln, cells=rest)))
        if beside:
            right.append((i, replace(ln, cells=[moved(c) for c in beside])))
    lines = left + right + under
    return replace(page, lines=[ln for _, ln in lines]), [i for i, _ in lines]


_TITLE = {"name": "Security", "quantity": "Quantity", "price": "Price", "value": "Value", "code": "Ticker"}


def _titled(page: PageInfo, columns: list[Column]) -> h._Page | None:
    """The page as ``holdings`` reads it, with plain titles over the columns in place of the printed ones."""
    table = _table(page)
    figures = [c.x0 for c in columns if c.role in FIGURES]
    if not table or not figures:
        return None
    first = page.lines[table[0][0]].bbox[1]
    printed = [max(w.top for w in t.words) for t in h._titles(page.lines) if t.words and t.top < first - 1]
    # the name of the first row may stand on lines of its own under the printed titles
    near = bool(printed) and first - max(printed) <= NAME_HEIGHT
    top = max(printed) if near else first - h.TITLE_GAP
    words = [
        h.Word(_TITLE.get(c.role, "%"), c.x0, c.x1, top)
        for c in columns
        if c.role in _TITLE or c.x0 > min(figures)
    ]
    return h._Page(page, titles=[h._Titles(top, words)])


def _proven_rows(page: PageInfo, columns: list[Column]) -> list[h.Holding]:
    """The rows whose own figures prove them once the columns are known."""
    titled = _titled(page, columns)
    return h._read(titled) if titled else []


def learned_rows(page: PageInfo) -> list[h.Holding]:
    """The holdings a page proves under the columns the model gives it, for titles nobody has listed. Each
    must print a quantity: names and amounts that only add up to a total may as well be asset classes,
    accounts or the movements of a year. Cash counts beside such a holding."""
    columns = guess_columns(page)
    value = next((c for c in columns if c.role == "value"), None)
    if value is None or (_MOVED_PAR.search(value.title) and not _MARKET.search(value.title)):
        return []
    moved = moves_from(page)
    rows = [
        r
        for r in _proven_rows(page, columns)
        if r.line < moved and not _TWO_FIGURES.search(_text(h._words(page.lines[r.line]), columns, value))
    ]
    counted = [r for r in rows if r.quantity is not None]
    kept = [r for r in rows if r in counted or r.proof == "cash"]
    coded = coded_rows(page, columns)
    if len({r.isin or r.code for r in coded}) >= TABLE_ROWS:
        return joined(kept if counted else [], coded)
    if len({r.name for r in counted}) < TABLE_ROWS:  # one or two products may multiply out by chance
        return []
    return kept


def _weighted(page: PageInfo, rows: list[h.Holding]) -> bool:
    """Whether the values are the printed shares of one same total: then they are the values of the list,
    whatever their title says."""
    totals = []  # the lowest and the highest total each row allows
    for r in rows:
        shares = re.findall(r"(\d{1,2}[.,]\d{1,2}) ?%", page.lines[r.line].text)
        if (
            len(shares) == 1
            and (share := Decimal(shares[0].replace(",", "."))) > Decimal("0.05")
            and r.value > 0
        ):
            half = Decimal("0.006") if len(re.split("[.,]", shares[0])[1]) == 2 else Decimal("0.06")
            totals.append((r.value * 100 / (share + half), r.value * 100 / (share - half)))
    if len(totals) < WEIGHTS or len(totals) < 0.9 * len(rows):
        return False
    low, high = max(a for a, _ in totals), min(b for _, b in totals)
    return low <= high and len({r.value for r in rows}) > WEIGHTS


def coded_rows(page: PageInfo, columns: list[Column]) -> list[h.Holding]:
    """Rows that print a security number (ISIN, or CUSIP in most of the rows) and one clear amount under a
    title that says value: no arithmetic needed. A list of prices has another title."""
    if not any(c.role == "value" for c in columns):
        return []
    moved = moves_from(page)
    rows = [
        r for r in read_rows(page, columns) if r.line < moved and (r.isin or _CODE.fullmatch(r.code or ""))
    ]
    if not (any(c.role == "value" and h._role(c.title) == "value" for c in columns) or _weighted(page, rows)):
        return []
    if not _mostly_cusips([r.code or "" for r in rows if not r.isin]):
        rows = [r for r in rows if r.isin]
    return [replace(r, proof="isin") if r.proof == "confirmed" else r for r in rows]


def _coins(text: str) -> set[str]:
    return {m.group() for m in h.CURRENCY.finditer(text)}


def _currency(line: str, cells: dict[str, str], title: str) -> tuple[str | None, frozenset[str]]:
    """The currency of a row's value: printed with it, in its column title, or in the currency column. Without
    one, the currencies the row prints elsewhere but in its name: they may or may not be the value's."""
    for text in (cells["value"], title, cells.get("currency", "")):
        if len(coins := _coins(text)) == 1:
            return coins.pop(), frozenset()
    return None, frozenset(_coins(line.replace(cells.get("name") or "\n", " ")))


def _whole_name(titled: h._Page | None, line: int, stop: int) -> tuple[str, list[str]]:
    """The name of the row on ``line`` and the texts printed for it; ``stop``: line of the row before."""
    if titled is None:
        return "", []
    row = titled.rows[line]
    block = h._assign(row, titled.titles)
    return titled.name(row, block, stop) if block else ("", [])


def _second_lines(page: PageInfo, columns: list[Column], by: dict[str, Column]) -> dict[int, str]:
    """Line of a row -> the text right below it, on a page where most rows print the second half of their
    name there."""
    if "name" not in by:
        return {}
    lines = [h._words(ln) for ln in page.lines]
    valued = [i for i, ws in enumerate(lines) if h._NUMBER.match(_text(ws, columns, by["value"]) or "-")]
    valued = [i for i in valued if re.search(r"\d", _text(lines[i], columns, by["value"]))]
    below = {}
    for i in valued:
        ws = lines[i + 1] if i + 1 < len(lines) else []
        text = _text(ws, columns, by["name"])
        if text and len(_in(ws, columns, by["name"])) == len(ws) and not h._TOTAL.match(text):
            below[i] = text
    return below if 2 * len(below) > len(valued) else {}


def _is_year(text: str, line: str) -> bool:
    """ "2024" of a date in words: "Investments portfolio as at 31 July 2024"."""
    return bool(
        re.fullmatch(r"(?:19|20)\d\d", text)
        and re.search(rf"\b\d{{1,2}}(?:st|nd|rd|th|\.)? [^\W\d_]{{3,}},? {text}\b", line)
    )


def read_rows(page: PageInfo, columns: list[Column]) -> list[h.Holding]:
    """The rows of the table, read by its confirmed columns. A row needs a name and one clear value, and a
    figure in every other confirmed column of figures; a total is no row."""
    by = {c.role: c for c in columns if c.role != "ignore"}
    if "value" not in by or not ("name" in by or "code" in by):
        return []
    rows = [h._row(i, ln) for i, ln in enumerate(page.lines)]
    mark = h._decimal_mark(rows) or page.mark
    titled = _titled(page, columns)
    below = _second_lines(page, columns, by)
    out: list[h.Holding] = []
    for row in rows:
        words = h._words(page.lines[row.line])
        cells = {role: _text(words, columns, c) for role, c in by.items()}
        numbers = []
        for role in ("quantity", "price", "value"):
            text = cells.get(role, "")
            if role not in by:
                continue
            if (
                h._DATE_ONLY.match(text)
                or not h._NUMBER.match(text)
                or not re.search(r"\d", text)
                or _TWO_FIGURES.search(text)
                or _is_year(text, page.lines[row.line].text)
            ):
                break
            c = by[role]
            numbers.append(h.Number(text, c.x0, c.x1, role=role, amounts=h.readings(text, mark)))
        else:
            # a name may run over several lines or stand above its figures
            whole, texts = _whole_name(titled, row.line, out[-1].line if out else -1)
            name = whole if _NAMED.search(whole) else cells.get("name") or cells.get("code") or ""
            if not (_NAMED.search(name) or h.is_cusip(name)) or h._TOTAL.match(page.lines[row.line].text):
                continue
            coded = ISIN_RE.match(name)
            if coded and re.search(r"[^\W\d_]{2}", name[coded.end() :]):
                name = name[coded.end() :].strip()  # "IT0005086886 BTP 1,35%": the code has its own field
            if (more := below.get(row.line)) and more not in name:
                name = f"{name} {more}"
            read = h.Row(row.line, row.top, numbers, words, row.cells)
            clear = {n.role: n.amounts[0] if len(n.amounts) == 1 else None for n in numbers}
            value, quantity, price, proof = h._proven(read) or (
                clear["value"],
                clear.get("quantity"),
                clear.get("price"),
                "confirmed",
            )
            if value is None or value == 0:
                continue
            line = page.lines[row.line].text
            code = cells.get("code") or None
            isin = next(
                (i for i in ISIN_RE.findall(" ".join([code or "", line, *texts])) if is_valid_isin(i)), None
            )
            currency, beside = _currency(line, cells, by["value"].title)
            out.append(
                h.Holding(
                    name,
                    value,
                    row.line,
                    proof,
                    quantity,
                    price,
                    code=None if isin else code,
                    isin=isin,
                    symbol=h._symbol(cells["value"]),
                    currency=currency,
                    beside=beside,
                )
            )
    return out


def joined(rows: list[h.Holding], more: list[h.Holding]) -> list[h.Holding]:
    """``rows`` with those of ``more`` they do not hold yet, in the page's order."""
    new = [
        r
        for r in more
        if not any(r.line == o.line or (r.value == o.value and abs(r.line - o.line) <= NEAR) for o in rows)
    ]
    return sorted([*rows, *new], key=lambda r: r.line) if new else rows


def _without_groups(rows: list[h.Holding]) -> list[h.Holding]:
    """``rows`` without the groups printed above their members: "France" over the French shares. A group
    prints no quantity; over a single member, it is one only when that member says more than it does."""
    kept: list[h.Holding] = []
    for row in reversed(rows):
        group = False
        if row.quantity is None and not row.isin and not row.code and row.proof in ("list", "confirmed"):
            added = Decimal(0)
            for n, member in enumerate(kept, 1):
                added += member.value
                told = member.quantity is not None or member.isin or member.code
                exact = row.value % 1 or n == 1  # rounded to units, a group may differ by one for each member
                if abs(added - row.value) <= (Decimal("0.01") if exact else 1) * (n - 1) and (n > 1 or told):
                    group = True
                    break
        if not group:
            kept.insert(0, row)
    return kept


def _only_last_is_figure(cells: Sequence[Cell]) -> bool:
    return [bool(h._NUMBER.match(c.text)) for c in cells] == [False] * (len(cells) - 1) + [True]


def _names_and_amounts(page: PageInfo) -> list[Column]:
    """The two columns of a list that prints one amount on each line, at its end, after the name and perhaps
    the kind of product and a currency sign."""
    found = []
    for ln in page.lines:
        cells = [c for c in ln.cells if c.text.strip() not in ("$", "€", "£")]
        texts = cells[:-1]
        if 1 <= len(texts) <= 2 and _only_last_is_figure(cells):
            last = cells[-1]
            found.append((ln, texts[0], last, texts[1:]))
    rows = [r for r in found if len(r[0].cells) == 2]
    rows = rows if len(rows) >= LIST_ROWS else found
    if len(rows) < LIST_ROWS:
        return []
    ends = median(r[2].bbox[2] for r in rows)
    amounts = [r for r in rows if abs(r[2].bbox[2] - ends) <= SAME_PLACE]
    if len(amounts) < LIST_ROWS:  # the figures do not stand under each other
        return []
    starts, left = median(r[1].bbox[0] for r in amounts), min(r[2].bbox[0] for r in amounts)
    first = amounts[0][0].bbox[1]
    title = " ".join(
        c.text
        for ln in page.lines
        if first - 4 * h.TITLE_GAP <= ln.bbox[1] < first
        for c in ln.cells
        if c.bbox[0] < ends and c.bbox[2] > left
    )
    kinds = [r[3][0].bbox for r in amounts if r[3]]  # "Private Equity", in a column of its own
    between = [Column(x0=median(b[0] for b in kinds), x1=median(b[2] for b in kinds))] if kinds else []
    return [
        Column(x0=starts, x1=min(starts + 1, left), role="name"),
        *between,
        Column(x0=left, x1=ends, role="value", title=title[:80]),
    ]


def _balances_from(page: PageInfo) -> int:
    """The line that opens "Cash balances by fund": the same money by account, not what is held."""
    lines = (i for i, ln in enumerate(page.lines) if _BALANCES.search(ln.text))
    return next(lines, len(page.lines))


def _trades_from(page: PageInfo) -> int:
    """The line before the first row of a table whose rows each say "Purchase" or "Sale"."""
    rows = [
        (i, any(_TRADE.fullmatch(c.text.strip()) for c in ln.cells))
        for i, ln in enumerate(page.lines)
        if len(ln.cells) > 3 and sum(bool(h._NUMBER.match(c.text)) for c in ln.cells) > 1
    ]
    first = next((i for i, trade in rows if trade), len(page.lines))
    after = [trade for i, trade in rows if i >= first]
    return first - 1 if sum(after) >= TRADES and 2 * sum(after) > len(after) else len(page.lines)


def moves_from(page: PageInfo) -> int:
    """The line whose titles open a list of payments or purchases: what follows is not held."""
    return min(_moves_titled(page), _trades_from(page))


def _moves_titled(page: PageInfo) -> int:
    text = "\n".join(ln.text for ln in page.lines)
    earned = not _MARKET.search(text)
    for i, line in enumerate(page.lines):
        titles = [c.text for c in line.cells]
        if len(titles) == 1 and (
            (_CONFLICTS.search(line.text) and len(line.text.split()) <= 8)
            or (earned and _EARNED.match(line.text))
        ):
            return i
        if len(titles) > 4 and _ROLLED.search(line.text):
            return i
        if (
            len(titles) == 1
            and len(line.text.split()) <= 8
            and (_GIVEN.match(line.text) or _SCHEDULE.match(line.text))
        ):
            return i
        if len(titles) > 2 and not any(h._NUMBER.match(t) for t in titles) and _MOVED.search(line.text):
            return len(page.lines) if _HELD_TITLE.search(text) else i
    return len(page.lines)


def moves_go_on(page: PageInfo, before: PageInfo) -> bool:
    """Whether a page begins with more rows of the list of trades the page before ended with, and prints no
    other titles."""
    if moves_from(before) >= len(before.lines):
        return False
    first = next((ln for ln in page.lines[:3] if len(ln.cells) > 2), None)  # no heading or text before it
    if first is None or not any(h._NUMBER.match(c.text) for c in first.cells):
        return False
    titled = (ln for ln in page.lines if sum(h._role(c.text) is not None for c in ln.cells) > 1)
    return all(_MOVED.search(ln.text) for ln in titled)


def goes_on(page: PageInfo, before: PageInfo) -> bool:
    """Whether the list on the page ``before`` goes on here: the same titles again, or rows from the top."""

    def titles(p: PageInfo) -> set[str]:
        return {ln.text for ln in p.lines if len(ln.cells) > 2 and not any(ch.isdigit() for ch in ln.text)}

    top = [ln for ln in page.lines if ln.text][:2]
    rows = any(is_valid_isin(w.text) for ln in top for w in h._words(ln))
    return rows or not titles(page).isdisjoint(titles(before))


def listed(pages: Sequence[PageInfo]) -> dict[int, list[h.Holding]]:
    """Long lists that print no price but add up to their printed total, over one or more pages: position in
    ``pages`` -> rows. The total proves the list as a whole. A short list may as well be asset classes, so it
    stays for a person to confirm."""
    out: dict[int, list[h.Holding]] = {}
    items: list[tuple[int, h.Holding]] = []  # since the title of the list
    columns: list[Column] = []
    done: set[int] = set()  # the items that a total proved
    groups = ""  # the lines that print a total
    proven: set[Decimal] = set()  # the totals of the lists read
    sections: list[int] = []  # where the rows after each total begin
    for i, printed in enumerate(pages):
        goes_on = bool(items) and items[-1][0] == i - 1
        split = side_by_side(printed, SIDE_ROWS if goes_on else LIST_ROWS)
        page, origin = split or (printed, list(range(len(printed.lines))))
        before, columns = columns, guess_columns(page)
        if (goes_on or split) and not any(c.role == "value" for c in columns):
            columns = before if goes_on else _names_and_amounts(page)  # a list without titles of its own
        bare = not columns and bool(columns := _names_and_amounts(page))  # one amount on each line
        value = next((c for c in columns if c.role == "value"), None)
        if not (items and items[-1][0] == i - 1):
            items, sections, done = [], [], set()
        if value is None:
            continue
        read = {r.line: r for r in read_rows(page, columns)}
        moved, kinds = min(moves_from(printed), _balances_from(printed)), h.kind_lines(printed)
        # the titles of two columns may run into each other, so any of them may say value; rows with an ISIN
        # are products without it
        products = sum(1 for r in read.values() if r.isin) > len(read) / 2
        if not (items or split or products or any(h._role(c.title) == "value" for c in columns)):
            continue
        titled = _titled(page, columns)
        rows = titled.rows if titled else []
        if (goes_on or split or bare) and not titled:
            rows = [h._row(n, ln) for n, ln in enumerate(page.lines)]
        for row in rows:
            if origin[row.line] > moved:
                break
            if origin[row.line] in kinds:
                continue
            words = h._words(page.lines[row.line])
            text = _text(words, columns, value)
            amounts = h.readings(text, h._decimal_mark(rows) or page.mark) if h._NUMBER.match(text) else []
            if len(amounts) != 1 or not re.search(r"\d", text) or h._DATE_ONLY.match(text):
                continue
            if _is_year(text, page.lines[row.line].text):
                continue
            name = _text(words, columns, next((c for c in columns if c.role == "name"), value))
            total = h._TOTAL.match(page.lines[row.line].text) or _ENDS_TOTAL.search(name)
            if total or not _NAMED.search(name):
                unit = Decimal("0.005") if amounts[0] % 1 or re.search(r"[.,]\d\d$", text) else Decimal("0.5")
                # right after a proven list, a shorter one is its next part
                least = SHORT_LIST if proven and i - max(out) <= 1 else LIST_ROWS
                starts = {
                    0,
                    *sections,
                    *(n for n, (at, _) in enumerate(items) if n and items[n - 1][0] != at),
                }
                close: list[tuple[Decimal, int]] = []
                for start in starts if amounts[0] > 100 else ():  # shares add up to 100 at most
                    some = items[start:]
                    off = abs(sum((r.value for _, r in some), Decimal(0)) - amounts[0])
                    if len(some) < least or off > unit * (len(some) + 1) or amounts[0] in proven:
                        continue
                    if len(some) < LIST_ROWS and sum(r.name.lower() in groups for _, r in some) > 1:
                        continue  # "CD Negotiable": the groups of holdings of the lists before, once more
                    close.append((off, start))
                if close:
                    # the exact sum: small figures of another table before the list would hide in the rounding
                    proven.add(amounts[0])
                    for n, (at, r) in enumerate(items[(start := min(close)[1]) :], start):
                        # a total of totals proves the short lists between the long ones
                        if n not in done and not _NO_HOLDING.match(r.name) and not OWED.match(r.name):
                            out.setdefault(at, []).append(r)
                            done.add(n)
                sections = sorted({*sections, len(items)})
                groups += page.lines[row.line].text.lower() + "\n"
                continue
            if row.line in read:
                r = replace(read[row.line], line=origin[row.line])
                items.append((i, replace(r, proof="list") if r.proof == "confirmed" else r))
            elif _NAMED.search(name) and amounts[0]:
                proof = "cash" if h._CASH.match(name) else "list"
                items.append(
                    (i, h.Holding(name, amounts[0], origin[row.line], proof, symbol=h._symbol(text)))
                )
    return out


def with_columns(page: PageInfo, rows: list[h.Holding], columns: list[Column]) -> list[h.Holding]:
    """``rows``, the holdings a page proves, with those its confirmed columns add, in the page's order."""
    proven = [
        # names and amounts that only add up may be asset classes: a person looks at them
        replace(r, proof="confirmed") if r.proof == "list" and r.quantity is None else r
        for r in _proven_rows(page, columns)
    ]
    return joined(joined(rows, proven), read_rows(page, columns))


def add_confirmed(page: PageInfo, rows: list[h.Holding], layouts: Sequence[Layout]) -> list[h.Holding]:
    """``rows``, the holdings a page proves, with those a confirmed layout adds; without a layout, with those
    the page proves under the columns the model gives it."""
    kinds = h.kind_lines(page)
    found = _with_model(page, _at_market(page, rows), layouts)
    return [r for r in found if r.line not in kinds and not OWED.match(r.name)]


def _at_market(page: PageInfo, rows: list[h.Holding]) -> list[h.Holding]:
    """``rows``, proven by the total of their book values, with their market values when the page prints
    those too and they add up to their own total."""
    listed = [r for r in rows if r.proof == "list"]
    columns = guess_columns(page) if len(listed) >= TABLE_ROWS else []
    market = next((c for c in columns if c.role == "value" and _MARKET.search(c.title)), None)
    if market is None:
        return rows
    mark = h._decimal_mark([h._row(i, ln) for i, ln in enumerate(page.lines)]) or page.mark

    def printed(line: int) -> Decimal | None:
        text = _text(h._words(page.lines[line]), columns, market)
        amounts = h.readings(text, mark) if h._NUMBER.match(text) and re.search(r"\d", text) else []
        return amounts[0] if len(amounts) == 1 else None

    values = {r.line: v for r in listed if (v := printed(r.line))}
    if len(values) < 0.8 * len(listed) or all(values.get(r.line) == r.value for r in listed):
        return rows
    last = max(values)
    added = sum(values.values(), Decimal(0))
    totals = [v for i in range(last + 1, len(page.lines)) if (v := printed(i))]
    if not any(abs(t - added) <= len(values) for t in totals):
        return rows
    return [
        replace(r, value=values[r.line]) if r.line in values else r
        for r in rows
        if r.proof != "list" or r.line in values
    ]


def _with_model(page: PageInfo, rows: list[h.Holding], layouts: Sequence[Layout]) -> list[h.Holding]:
    split = side_by_side(page)
    one = split[0] if split else page
    layout = confirmed(one, layouts)
    if not split:
        found = with_columns(page, rows, layout.columns) if layout else joined(rows, learned_rows(page))
        return _without_groups(found)
    found = with_columns(one, [], layout.columns) if layout else learned_rows(one)
    found = [replace(r, line=split[1][r.line]) for r in found]
    # one line prints two holdings here, so a row read before stays only on a line that gives none now
    taken = {r.line for r in found}
    return _without_groups(sorted([*found, *(r for r in rows if r.line not in taken)], key=lambda r: r.line))
