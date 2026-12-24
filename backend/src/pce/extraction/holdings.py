"""Holdings read by the titles of their columns, for statements that print no ISIN (SC-5.70).

Every bank lays its holdings table out differently, so a figure is taken for what the title above it says
(quantity, price, value), wherever the column stands. A row is a holding only when the page proves it:
quantity x price gives the value, or the quantity is the value (a money market fund at 1.00), or, in a list
of balances, the rows add up to a printed subtotal. Where the titles say too little, the same product on
several rows names the columns instead. A cash row needs only its name. Transactions, cost
basis, opening balances, purchase lots and subtotals are not holdings.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from itertools import combinations, pairwise, product

from ..finance.isin import ISIN_RE, is_valid_isin
from .layout import Line, PageInfo
from .vocab import printed_dates

_Proof = tuple[Decimal, Decimal | None, Decimal | None, str]  # value, quantity, price, how

_NUMBER = re.compile(
    r"^[-−–+(]*(?:[$£€]|CHF|EUR|USD|GBP)?[-−–]?\s*"
    r"(?:\d{1,3}(?: \d{3})+(?:[.,]\d+)?|\d[\d.,'’]*|\.\d+)\)?-?(?:[A-Za-z*]|\s?%)?$"
)
_OTHER = re.compile(
    r"cost|basis|gain|loss|income|change|opening|beginning|previous|prior|average|\bavg|interest|"
    r"yield|%|percent|alloc|maturity|\bdate|acquired|amount|proceeds|purchase|unreal|annual|\bmult|"
    r"einstand|fällig|rendite|gewinn|verlust|zins|datum|anteil am|durchschnitt|vorjahr|"
    r"carico|acquisto|medio|utile|perdit|rateo|\bdata\b|peso|weight|rating|charge|"
    r"\bkauf|book value|buchwert|coût|revient|achat|moyen|plus-value|moins|intérêt|rendement|poids",
    re.I,
)
_PRICE = re.compile(
    r"pric|\bnav\b|per unit|per share|kurs(?!wert)|\bpreis|prezzo|quotazione|cours|\bprix", re.I
)
_QUANTITY = re.compile(
    r"quantit|\bqty|\bunits?\b|\bshares?\b|units/|yourunit|youown|\bnominal|stück|anzahl|menge|bestand|"
    r"\bnumero|\bnombre|\bparts\b|\btitres",
    re.I,
)
_VALUE = re.compile(r"value|balance|kurswert|marktwert|\bwert|valore|valeur|saldo|solde|betrag in", re.I)
_ACCRUAL = re.compile(r"^accrual", re.I)  # added to units x price in the balance (New Zealand funds)
_FACE = re.compile(r"par value|face value|nominal|valeur nominale|valore nominale", re.I)
_MULTIPLIER = re.compile(r"^mult(?:iplier)?$|contract size", re.I)
_NAMES = re.compile(
    r"^(?:security|securities|description|fund|name|investment|holding|asset|product|position|symbol|"
    r"instrument|company|unternehmen|gesellschaft|azienda|société|bezeichnung|titel|wertpapier|descrizione|titolo|strumento|désignation|libellé|valeurs?$)",
    re.I,
)
# The names under one of these are single products, never an asset class or an account.
_PRODUCTS = re.compile(
    r"^(?:security|securities|funds?|holdings?|instrument|titel|wertpapiere?|fonds|titol[oi]|strumento|fond[oi]|"
    r"titres?|libellé)\b|^investments?$",
    re.I,
)
_PROSE = re.compile(r"\b(?:the|and|you|this|that|is|are|will|for|which|any)\b", re.I)
_NOT_A_TITLE = re.compile(r"\d[.,]\d+ ?%|: ?")  # "EQUITIES 1.00% of Portfolio", "CUSIP: 123456789"
_DATE_ONLY = re.compile(r"^\(?\d{1,2}[./]\d{1,2}[./]\d{2,4}\)?$")  # "Market value (30.06.26)"
_LOTS = re.compile(r"\blots?\b", re.I)
# A table under one of these lists what was bought, sold or paid, not what is held.
_MOVEMENTS = re.compile(
    r"transaction|activity type|settle?ment|trade date|\bbought|\bsold|liquidation|process|"
    r"transazion|operazion|buchung|movimento",
    re.I,
)
_CASH = re.compile(
    r"^(?:cash|cash balance|cash account|total cash|cash & cash (?:equivalents|investments)|"
    r"(?:margin|short account) balance|liquidität|kontokorrent|liquidità|"
    r"conto corrente|liquidités|bar(?:geld|bestand|mittel)?|(?:solde d[’'])?encaisse)\b[^a-z]*$",
    re.I,
)
_TOTAL = re.compile(r"^(?:sub-?)?total|^summe|^totale|^gesamt", re.I)
_NOT_A_NAME = re.compile(
    r"^(?:sub-?)?total|^summe|^totale|^gesamt|^purchase date|^dividend reinvest|^original|^net |"
    r"^\(|^[A-Z][a-z]+ [A-Z][a-z]+: |^page|^seite|^account|^prior|^opening|^closing|^ending",
    re.I,
)
_DATE = re.compile(
    r"^[-*]*\d{1,2}[/.]\d{1,2}[/.]\d{2,4}\b|^\d{4}-\d{2}-\d{2}\b|^(?:\d{1,2} )?[A-Z][a-z]{2} \d{1,2},? \d{4}$"
)
_CODE = re.compile(
    r"(?:CUSIP|Security Identifier|Symbol|Valor|WKN)(?: (?:No|Nr)\.?)?\s*:\s*([A-Z0-9]{2,12})", re.I
)
_CODE_LABEL = re.compile(r"\b(?:CUSIP|ISIN|Security Identifier|Symbol|Valor|WKN)\b[^:]{0,4}:", re.I)
# "Pioneer Fundamental Growth K - PFGKX", "APPLE INC (AAPL)", "Select Portfolio (RBF5657)"
_NAME_CODE = re.compile(r"(?:\s-\s([A-Z]{2,5}\d?)|\(([A-Z]{2,5}\d{0,5})\))(?=\s|$)")
_CODE_TITLE = re.compile(r"symbol|cusip|ticker|valor\b|valoren|\bwkn\b", re.I)
_QUALIFIER = re.compile(
    r"^(?:market|closing|opening|ending|beginning|average|avg\.?|cost|book|unit|prior|purchase|annual|total|"
    r"est\.?|estimated|adjusted|unrealized|accrued|current|per|/|-)$",
    re.I,
)
TITLE_WORDS = 12  # a longer cell is a sentence, not one or more column titles
TITLE_GAP = 14.0  # points between the stacked lines of one title
OVERLAP = 1.5
TITLE_SHIFT = 10.0  # a title may stand this far beside its figures
SIDE_GAP = 40.0  # white space between the text beside a table and the table's names
SAME_COLUMN = 6.0  # right edges of the figures of one column
ARITHMETIC_ROWS = 3  # rows that must show the same product before it names the columns
COLUMN_GAP = 9.0  # white space between a name and the next column
NAME_SHIFT = 12.0  # names stand at their title, or a little to its left or right


@dataclass
class Word:
    text: str
    x0: float
    x1: float
    top: float = 0.0


@dataclass
class Number(Word):
    role: str | None = None


@dataclass
class Row:
    line: int
    top: float
    numbers: list[Number]
    words: list[Word]
    cells: list[Word]


@dataclass
class Holding:
    """One row of a holdings table. ``proof``: product, unit_price, subtotal or cash."""

    name: str
    value: Decimal
    line: int
    proof: str
    quantity: Decimal | None = None
    price: Decimal | None = None
    code: str | None = None
    isin: str | None = None
    symbol: str | None = None  # "$", as printed on the row
    dated: bool = field(default=False, repr=False)  # a purchase lot carries its date


@dataclass
class _Titles:
    """Column titles printed on one or more lines right above each other."""

    top: float
    words: list[Word] = field(default_factory=list)


def _words(line: Line) -> list[Word]:
    out: list[Word] = []
    for c in line.cells:
        whole = re.sub(r"(?<=\d) (?=[.,]\d\d$)", "", c.text.strip())  # "4,102 .22"
        if not c.words or _NUMBER.match(whole):
            out.append(Word(whole, c.bbox[0], c.bbox[2]))
            continue
        starts = [s for s, _ in c.words] + [len(c.text)]
        for (start, box), end in zip(c.words, starts[1:], strict=True):
            text = c.text[start:end].strip()
            if text:
                out.append(Word(text, box[0], box[2]))
    return out


def readings(text: str) -> list[Decimal]:
    """The amounts a printed number can mean: "3.500" is 3.5 or 3500, and the page's arithmetic decides."""
    t = re.sub(r"CHF|EUR|USD|GBP|[$£€%\s'’]|(?<=\d)[A-Za-z*]$", "", text)
    negative = t.startswith(("-", "−", "–", "(")) or t.endswith("-")
    t = t.strip("-−–+()")
    if not t or not re.fullmatch(r"\d[\d.,]*|[.,]\d+", t):
        return []
    dot, comma = t.count("."), t.count(",")
    if dot and comma:
        dec = "." if t.rfind(".") > t.rfind(",") else ","
        forms = [t.replace("," if dec == "." else ".", "").replace(dec, ".")]
    elif dot + comma > 1:
        forms = [re.sub("[.,]", "", t)]
    elif dot + comma == 1:
        forms = [re.sub("[.,]", ".", t)]
        if re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", t):
            forms.insert(0 if comma else 1, re.sub("[.,]", "", t))
    else:
        forms = [t]
    try:
        return [-Decimal(f) if negative else Decimal(f) for f in forms]
    except InvalidOperation:
        return []


def _role(title: str) -> str | None:
    if _MULTIPLIER.search(title):
        return "multiplier"
    if _ACCRUAL.search(title):
        return "accrual"
    if _FACE.search(title):  # the face value of a bond is its quantity
        return "quantity"
    if _OTHER.search(title):
        return "other"
    for role, pattern in (("price", _PRICE), ("value", _VALUE), ("quantity", _QUANTITY)):
        if pattern.search(title):
            return role
    return "code" if _CODE_TITLE.search(title) else None


def _title_words(line: Line) -> list[Word]:
    """The column titles on a line. Titles printed close together share a cell: a word that names another
    column, or opens one ("Market", "Cost"), starts the next title."""
    out: list[Word] = []
    for c in line.cells:
        words = _words(Line(line.page, [c], line.engine))
        if len(words) > TITLE_WORDS or (len(words) > 3 and _PROSE.search(c.text)):
            continue
        cell: list[Word] = []
        last = ""
        for w in words:
            now = _role(cell[-1].text) if cell else None
            opens = _QUALIFIER.match(w.text) and (not _QUALIFIER.match(last) or w.text == last)
            other = _role(w.text) not in (None, now) and not _QUALIFIER.match(last)
            if not cell or (now and (opens or other)):
                cell.append(Word(w.text, w.x0, w.x1, c.bbox[1]))
            else:
                cell[-1].text, cell[-1].x1 = f"{cell[-1].text} {w.text}", max(cell[-1].x1, w.x1)
            last = w.text
        out += [w for w in cell if len(w.text.split()) <= 5 and not _NOT_A_TITLE.search(w.text)]
    return out


def _is_amount(w: Word) -> bool:
    return bool(_NUMBER.match(w.text)) and any(ch.isdigit() for ch in w.text)


def _titles(lines: list[Line]) -> list[_Titles]:
    """Every block of column titles on the page, top to bottom. A block names at least two roles."""
    blocks: list[_Titles] = []
    last = -1e9
    for ln in lines:
        words = _title_words(ln)
        top = ln.bbox[1]
        amounts = sum(
            _is_amount(w) and bool(re.search(r"\d[.,]\d", w.text)) and not _DATE_ONLY.match(w.text)
            for w in words
        )
        named = sum(bool(_role(w.text)) for w in words)
        if amounts or not named:
            continue
        if top - last <= TITLE_GAP and blocks:
            blocks[-1].words += words
        else:
            blocks.append(_Titles(top, words))
        last = top
    return [b for b in blocks if any(_role(w.text) for w in b.words) and not _of_lots(b)]


def _of_lots(block: _Titles) -> bool:
    return any(_LOTS.search(w.text) for w in block.words)


def _movements_at(block: _Titles) -> float | None:
    """Where on the line a list of movements starts, when the block's titles name one."""
    return min((w.x0 for w in block.words if _MOVEMENTS.search(w.text)), default=None)


def _over(n: Number, block: _Titles) -> str:
    """The title of a figure's column: on each line the one that covers most of it, else, for the whole
    block, the nearest one beside it."""
    best: dict[float, tuple[float, str]] = {}
    for w in block.words:
        shared = min(w.x1, n.x1) - max(w.x0, n.x0)
        if shared >= -OVERLAP and shared > best.get(w.top, (-9.0, ""))[0]:
            best[w.top] = (shared, w.text)
    if not best:
        near = [(max(w.x0 - n.x1, n.x0 - w.x1), w.text) for w in block.words if _role(w.text)]
        return next((text for gap, text in sorted(near) if gap <= TITLE_SHIFT), "")
    return " ".join(text for _, (_, text) in sorted(best.items()))


def _title_dates(title: str) -> list[str]:
    return printed_dates(re.sub(r"\b(\d{1,2}[./]\d{1,2}[./])(\d\d)\b(?!\d)", r"\g<1>20\2", title))


def _latest(row: Row, titles: dict[int, str]) -> None:
    """ "Balance on 1/1/26" beside "Balance on 3/31/26": only the later one is the value."""
    dated = [(d, n) for n in row.numbers if n.role == "value" and (d := _title_dates(titles[id(n)]))]
    for d, n in dated:
        if d[-1] < max(other[-1] for other, _ in dated):
            n.role = "other"


def _assign(row: Row, above: list[_Titles]) -> _Titles | None:
    """Give each number of the row the role of the nearest title above it. Returns the block that named
    the value column."""
    source = None
    titles: dict[int, str] = {}
    for n in row.numbers:
        for block in () if "%" in n.text else reversed(above):
            title = _over(n, block)
            role = _role(title)
            if not role and title and any(_role(w.text) == "value" for w in block.words):
                role = "other"  # the table names this column, and not as one of ours
            if not role:
                continue
            start = _movements_at(block)
            n.role = "other" if start is not None and start <= n.x1 else role
            if n.role == "value":
                source, titles[id(n)] = block, title
            break
    _latest(row, titles)
    return source


def _assign_in_order(row: Row, block: _Titles) -> bool:
    """Some tables print their titles shifted from the figures, or over one another: as many cells as
    titles are paired in order, and the row's arithmetic still has to prove them."""
    titles: list[Word] = []
    for w in sorted(block.words, key=lambda w: w.x0):
        if titles and w.top != titles[-1].top and w.x0 <= titles[-1].x1:  # one title over two lines
            titles[-1] = Word(f"{titles[-1].text} {w.text}", titles[-1].x0, max(w.x1, titles[-1].x1))
        else:
            titles.append(w)
    roles = [_role(t.text) for t in titles]
    roles = roles[next((i for i, r in enumerate(roles) if r), len(roles)) :]
    if len(row.cells) <= len(roles) or not {"quantity", "price", "value"} <= set(roles):
        return False
    for cell, role in zip(row.cells[-len(roles) :], roles, strict=True):
        for n in row.numbers:
            if cell.x0 <= n.x0 and n.x1 <= cell.x1:
                n.role = role
    return True


def _row(index: int, line: Line) -> Row:
    words: list[Word] = []
    numbers: list[Number] = []
    for c in line.cells:
        inside = _words(Line(line.page, [c], line.engine))
        words += inside
        last = max((i for i, w in enumerate(inside) if re.search(r"[^\W\d_]{3}", w.text)), default=-1)
        for i, w in enumerate(inside):
            # "SPDR S&P 600 Small Cap": a whole number before more words belongs to the name
            if _is_amount(w) and (i > last or re.search(r"\d[.,]\d", w.text)):
                numbers.append(Number(w.text, w.x0, w.x1))
    return Row(index, line.bbox[1], numbers, words, [Word(c.text, c.bbox[0], c.bbox[2]) for c in line.cells])


def _close(a: Decimal, b: Decimal) -> bool:
    return b != 0 and abs(a - b) <= max(abs(b) * Decimal("0.005"), Decimal("0.02"))


def _proven(row: Row) -> _Proof | None:
    """(value, quantity, price, proof) when the row's own figures prove the value."""
    by = {
        r: [n for n in row.numbers if n.role == r]
        for r in ("quantity", "price", "value", "multiplier", "accrual")
    }
    extra = [Decimal(0), *(a for n in by["accrual"] for a in readings(n.text))]
    times = [Decimal(1), Decimal("0.01"), *(m for n in by["multiplier"] for m in readings(n.text))]
    for v in by["value"]:
        for value in readings(v.text):
            for q in (q for n in by["quantity"] for q in readings(n.text)):
                for p in (p for n in by["price"] for p in readings(n.text)):
                    plain = len(re.sub(r"\D", "", v.text)) < 3  # "2 x 2 = 4" proves nothing
                    if not plain and any(_close(q * p * t + a, value) for t in times for a in extra):
                        return value, q, p, "product"
                if not by["price"] and "." in str(value) and abs(q - value) <= Decimal("0.01"):
                    return value, q, None, "unit_price"
    return None


def _unit(text: str) -> Decimal:
    """Half of the last printed digit: what rounding may hide."""
    digits = re.search(r"[.,](\d+)\D*$", text)
    return Decimal(5).scaleb(-(len(digits.group(1)) if digits else 0) - 1)


def _products(row: Row) -> list[tuple[Number, Number, Number]]:
    """Every (quantity, price, value) among the figures of a row where the product gives the value to the
    last printed digit, per unit or per 100."""
    free = [
        n for n in row.numbers if n.role != "other" and "%" not in n.text and not _DATE_ONLY.match(n.text)
    ]
    found = []
    for q, p in combinations(free, 2):
        if min(len(re.sub(r"\D", "", n.text)) for n in (q, p)) < 2:
            continue
        # a whole number is a count and exact; a decimal one may be rounded
        slack = [_unit(n.text) if re.search(r"[.,]\d", n.text) else Decimal(0) for n in (q, p)]
        for v in free:
            if v in (q, p) or len(re.sub(r"\D", "", v.text)) < 4:
                continue
            for a, b, c in product(readings(q.text), readings(p.text), readings(v.text)):
                gap = abs(a) * slack[1] + abs(b) * slack[0]
                fits = any(abs(a * b * t - c) <= gap * t + _unit(v.text) for t in (1, Decimal("0.01")))
                if a and b and fits and gap < abs(c) / 200:
                    found.append((q, p, v))
                    break
    return found


def _by_arithmetic(rows: list[Row]) -> list[Row]:
    """Rows whose titles say too little: when one same column is the product of two others on several rows,
    the figures name the columns themselves. Two readings that disagree (cost and market value) prove
    neither. Sets the roles and returns the rows."""
    shapes: dict[tuple[int, ...], list[tuple[Row, tuple[Number, Number, Number]]]] = {}
    for row in rows:
        for trio in _products(row):
            for key, group in shapes.items():
                if all(abs(n.x1 - k) <= SAME_COLUMN for n, k in zip(trio, key, strict=True)):
                    group.append((row, trio))
                    break
            else:
                shapes[tuple(round(n.x1) for n in trio)] = [(row, trio)]
    groups = [g for g in shapes.values() if len({r.line for r, _ in g}) >= ARITHMETIC_ROWS]
    done: list[Row] = []
    for g in groups:
        lines = {r.line for r, _ in g}
        if any(o is not g and lines & {r.line for r, _ in o} for o in groups):
            continue
        for row, trio in g:
            for n in row.numbers:
                n.role = "other"
            for n, role in zip(trio, ("quantity", "price", "value"), strict=True):
                n.role = role
            done.append(row)
    return done


def _joined(words: list[Word]) -> str:
    text = " ".join(w.text for w in words)
    return re.sub(r"^[^\w(]+", "", _CODE_LABEL.split(text)[0]).strip()


def _name_at(words: list[Word], right: float, left: float | None) -> str:
    """The name on a line: the words left of the figures, up to the next column. ``left`` is where the
    title of the names stands; without one, what stands beside the table is left out by its distance."""
    if left is not None:
        kept = [w for w in words if w.x0 >= left - NAME_SHIFT and w.x1 <= right + OVERLAP]
        end = next(
            (i for i, (a, b) in enumerate(pairwise(kept), 1) if b.x0 - a.x1 > COLUMN_GAP),
            len(kept),
        )
        return _joined(kept[:end])
    out: list[Word] = []
    label = next(
        (i for i in range(len(words)) if _CODE_LABEL.match(" ".join(w.text for w in words[i:]))), None
    )
    for w in sorted((w for w in words[:label] if w.x1 <= right + OVERLAP), key=lambda w: -w.x0):
        if out and out[-1].x0 - w.x1 > SIDE_GAP:
            break
        out.append(w)
    return _joined(out[::-1])


def _is_name(text: str) -> bool:
    letters = [len(t) == 1 for t in text.split()]
    if len(letters) >= 6 and sum(letters) * 2 > len(letters):  # "S ta b le V a l u e": unreadable print
        return False
    return bool(
        re.search(r"[^\W\d_]{3}|\b[A-Z]{2}\b", text)
        and not _NOT_A_NAME.search(text)
        and not _DATE.match(text)
    )


def _code(name: str, texts: list[str], column: str | None = None) -> str | None:
    """The product code printed with a row: a CUSIP or security number before a ticker."""
    found = [m.group(1) for t in texts for m in _CODE.finditer(t)]
    if number := next((c for c in reversed(found) if any(ch.isdigit() for ch in c)), None):
        return number
    inside = [g for t in (name, *texts) for m in _NAME_CODE.finditer(t) for g in m.groups() if g]
    return next(iter([*filter(None, [column]), *inside, *found]), None)


class _Page:
    def __init__(self, page: PageInfo):
        self.lines = page.lines
        self.titles = _titles(page.lines)
        self.tops = [t.top for t in self.titles]
        self.rows = [_row(i, ln) for i, ln in enumerate(page.lines)]

    def above(self, row: Row) -> list[_Titles]:
        return self.titles[: bisect_right(self.tops, row.top - 1)]

    def moves(self, row: Row) -> bool:
        above = self.above(row)
        return bool(above) and _movements_at(above[-1]) is not None

    def left(self, block: _Titles, right: float) -> float | None:
        """Left edge of the table: its title for the names, when it has one."""
        return min((w.x0 for w in block.words if _NAMES.match(w.text) and w.x1 < right), default=None)

    def code_column(self, row: Row, block: _Titles) -> str | None:
        """The code in a column of its own ("SYMBOL/CUSIP")."""
        first = min(n.x0 for n in row.numbers if n.role in ("quantity", "price", "value"))
        titles = [w for w in block.words if _role(w.text) == "code" and w.x0 < first]
        return next(
            (
                w.text
                for t in titles
                for w in row.words
                if w.x0 <= t.x1
                and w.x1 >= t.x0
                and all(o.x1 > w.x0 or w.x0 - o.x1 > COLUMN_GAP for o in row.words)
                and re.fullmatch(r"[A-Z0-9.]{1,12}", w.text)
            ),
            None,
        )

    def name(self, row: Row, block: _Titles, stop: int) -> tuple[str, list[str]]:
        """(name, texts printed for the row). ``stop``: line of the holding before this row."""
        figures = [n.x0 for n in row.numbers if n.role in ("quantity", "price", "value")]
        right, last = min(figures), max(figures)
        left = self.left(block, right)
        if left is not None and any(w.x0 == left and _role(w.text) == "code" for w in block.words):
            before = [w.x0 for w in row.words if left - 2 * SIDE_GAP < w.x0 and w.x1 < left - OVERLAP]
            left = min(before, default=left)  # the names stand, without a title, before the codes
        wide = max(right, (left or 0) + 150)  # a name on a line of its own may run over the figures' columns
        texts = [ln.text for ln in self.lines]
        below = []
        for r in self.rows[row.line + 1 : row.line + 3]:
            if any(right <= n.x0 <= last and re.search(r"[.,]\d\d", n.text) for n in r.numbers) or not (
                t := _name_at(r.words, wide, left)
            ):
                break
            below.append((r, t))
        after = [texts[r.line] for r, _ in below]
        taken = {n.x0 for n in row.numbers if n.role and re.search(r"\d[.,]\d", n.text)}
        own = _name_at([w for w in row.words if w.x0 not in taken], right, left)
        if _is_name(own):
            return own, [texts[row.line], *after]
        above = [
            (r, t)
            for r in self.rows[stop + 1 : row.line]
            if r.top > block.top and _is_name(t := _name_at(r.words, wide, left))
        ]
        if not above:
            return "", []
        # The line that also prints the product's code names it; otherwise the nearest line does.
        r, name = next(((r, t) for r, t in above if _CODE.search(texts[r.line])), above[-1])
        if below and not own and row.top - r.top < 6 and below[0][0].top - row.top < 6:
            name = f"{name} {below[0][1]}"  # "Avantis Emerging Markets Equity" / figures / "ETF"
        return name, [*texts[r.line : row.line + 1], *after]


def _listed(block: _Titles, rows: list[tuple[Row, str, Decimal]]) -> list[tuple[Row, str, Decimal]]:
    """The products of a list that prints only a balance each. The list proves them when they add up to its
    printed subtotals, or when every balance is the printed share of one same total. A row with fewer
    figures than the others is a subtotal."""
    roles = {_role(w.text) for w in block.words}
    if "price" in roles or not (
        "quantity" in roles
        or any(_PRODUCTS.match(w.text) and _role(w.text) in (None, "code") for w in block.words)
    ):
        return []
    named = [r for r in rows if r[1]]
    if not named:
        return []
    usual = max((len(r.numbers) for r, _, _ in named), key=[len(r.numbers) for r, _, _ in named].count)
    single = [r for r in named if len(r[0].numbers) >= usual]
    totals = []
    for row, _, value in single:
        share = next((n for n in row.numbers if "%" in n.text), None)
        if share and (pct := readings(share.text)) and pct[0]:
            totals.append((value / pct[0], Decimal("0.006") / abs(pct[0])))
    if len(single) >= 3 and len(totals) == len(single):
        low, high = max(t * (1 - e) for t, e in totals), min(t * (1 + e) for t, e in totals)
        if low <= high:
            return single
    return _subtotalled(rows)


def _subtotalled(rows: list[tuple[Row, str, Decimal]]) -> list[tuple[Row, str, Decimal]]:
    """Rows of a list of balances that add up to a printed subtotal, right above or right below them. The
    subtotal itself is not a holding; rows that add up to nothing are not proven."""
    kept: list[tuple[Row, str, Decimal]] = []
    named = [r for r in rows if r[1]]
    i = 0
    while i < len(named):
        total, acc = named[i][2], Decimal(0)
        for j in range(i + 1, len(named)):
            acc += named[j][2]
            if j - i >= 2 and _close(acc, total):
                kept += named[i + 1 : j + 1]
                i = j
                break
            if acc > total * Decimal("1.01"):
                break
        i += 1
    if kept:
        return kept
    acc_rows: list[tuple[Row, str, Decimal]] = []
    for r in rows:
        if len(acc_rows) >= 2 and _close(sum((a[2] for a in acc_rows), Decimal(0)), r[2]):
            kept += acc_rows
            acc_rows = []
        elif not r[1]:  # a printed total that the rows above do not reach
            acc_rows = []
        else:
            acc_rows.append(r)
    return kept


def _is_lot(h: Holding, parent: Holding) -> bool:
    """A purchase lot repeats, with its date, part of the holding right above it."""
    a, b = set(h.name.upper().split()), set(parent.name.upper().split())
    same = len(a & b) * 2 >= min(len(a), len(b))
    return h.dated and not parent.dated and same and abs(h.value) <= abs(parent.value)


def _symbol(text: str) -> str | None:
    return next((s for s in "$£€" if s in text), None)


def _by_titles(row: Row, above: list[_Titles]) -> tuple[_Titles | None, _Proof | None]:
    """The title block of a row's value, and what the row proves with the roles its titles give."""
    block = _assign(row, above) if row.numbers else None
    got = _proven(row) if block else None
    if got is None and row.numbers and above:
        by_place = [n.role for n in row.numbers]
        if _assign_in_order(row, above[-1]) and (got := _proven(row)):
            return above[-1], got
        for n, role in zip(row.numbers, by_place, strict=True):
            n.role = role
    return block, got


def read_page(page: PageInfo) -> list[Holding]:
    """The holdings a page proves, top to bottom."""
    p = _Page(page)
    out: list[Holding] = []
    cash: list[Holding] = []
    balances: dict[int, tuple[_Titles, list[tuple[Row, str, Decimal]]]] = {}
    stop = -1
    read = [(row, *_by_titles(row, p.above(row))) for row in p.rows]
    free = [
        row
        for row, _, got in read
        if got is None and not _DATE.match(row.words[0].text if row.words else "") and not p.moves(row)
    ]
    proven = {r.line: r for r in _by_arithmetic(free)}
    for row, block, got in read:
        if row.line in proven:
            block, got = (p.above(row) or [_Titles(row.top - TITLE_GAP)])[-1], _proven(row)
        if block is None:
            continue
        printed = next(n for n in row.numbers if n.role == "value").text
        if _TOTAL.match(p.lines[row.line].text) and (total := next(iter(readings(printed)), None)):
            balances.setdefault(id(block), (block, []))[1].append((row, "", total))
            continue
        name, texts = p.name(row, block, stop)
        if not name:
            continue
        if got is None:
            value = next(iter(readings(printed)), None)
            if value and _CASH.match(name):
                cash.append(Holding(name, value, row.line, "cash", symbol=_symbol(printed)))
                stop = row.line
            elif value and name in p.lines[row.line].text and not any(n.role == "price" for n in row.numbers):
                balances.setdefault(id(block), (block, []))[1].append((row, name, value))
            continue
        value, quantity, price, proof = got
        joined = " ".join(texts)
        h = Holding(
            name,
            value,
            row.line,
            proof,
            quantity,
            price,
            code=_code(name, texts, p.code_column(row, block)),
            isin=next((i for i in ISIN_RE.findall(joined) if is_valid_isin(i)), None),
            symbol=_symbol(printed),
            dated=any(_DATE.match(w.text.strip(",")) for w in row.words),
        )
        stop = row.line
        if not (out and _is_lot(h, next((o for o in reversed(out) if not o.dated), h))):
            out.append(h)
    for block, rows in balances.values():
        for row, name, value in _listed(block, rows):
            text = p.lines[row.line].text
            out.append(Holding(name, value, row.line, "list", code=_code(name, []), symbol=_symbol(text)))
    if out:  # an overview prints cash too: it counts beside the holdings only
        out += cash
    return sorted(out, key=lambda h: h.line)
