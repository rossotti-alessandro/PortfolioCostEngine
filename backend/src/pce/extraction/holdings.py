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
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from itertools import combinations, pairwise, product
from statistics import median

from ..finance.isin import ISIN_RE, is_valid_isin
from .layout import Line, PageInfo
from .vocab import printed_dates

_Proof = tuple[Decimal, Decimal | None, Decimal | None, str]  # value, quantity, price, how

_NUMBER = re.compile(
    r"^[-−–+(]*(?:[$£€]|CHF|EUR|USD|GBP|(?:SEK|NOK|DKK|JPY|CAD|AUD|HKD|SGD|SWF)(?=\d))?[-−–]?\s*"
    r"(?:\d{1,3}(?: \d{3})+(?:[.,]\d+)?|\d[\d.,'’]*|\.\d+)\)?-?(?:[A-Za-z*]|\s?[%$£€])?$"
)
_OTHER = re.compile(
    r"cost|basis|gain|loss|(?<!fixed )income|change|opening|beginning|previous|prior|average|\bavg|interest|"
    r"yield|%|percent|alloc|maturity|\bdate|acquired|amount|proceeds|purchase|unreal|annual|\bmult|"
    r"einstand|fällig|rendite|gewinn|verlust|zins|datum|anteil am|änderung|durchschnitt|vorjahr|"
    r"carico|acquisto|medio|utile|perdit|rateo|\bdata\b|peso|weight|rating|charge|"
    r"\bkauf|book value|buchwert|coût|prix de base|revient|achat|moyen|plus-value|moins|"
    r"\bamor(?:t|\b)|intérêt|rendement|poids|\bripresa|\bresiduo|\bpmc\b",
    re.I,
)
_PRICE = re.compile(
    r"pric|\bnav\b|per unit|per share|kurs(?!wert)|\bpreis|prezzo|quotazione|cours|\bprix|valeur liquidative|"
    r"\bpmkt\b",
    re.I,
)
_QUANTITY = re.compile(
    r"quantit|\bqty|\bunits?\b|\bshares?\b|units/|yourunit|youown|\bnominal|stück|\banteile\b|anzahl|menge|bestand|"
    r"\bnumero|\bnombre|\bparts\b|\btitres",
    re.I,
)
_VALUE = re.compile(
    r"value|\bmarket val\b|balance|\bwert(?!papier)|(?<!nenn)wert\b|valore|valeur|saldo|solde|betrag in|"
    r"valoraci[oó]n|valorizaci[oó]n",
    re.I,
)
_AT_MARKET = re.compile(r"\bmarket\b|mercato|march[ée]|marktwert|kurswert|fair value", re.I)
_AT_BOOK = re.compile(r"\bamor(?:t|\b)|\bbook\b|\bcost\b|bilancio|carico|buchwert|einstand|comptable", re.I)
_ACCRUAL = re.compile(r"^accrual", re.I)  # added to units x price in the balance (New Zealand funds)
_FACE = re.compile(r"par value|face value|nominal|valeur nominale|valore nominale", re.I)
_THOUSANDS = re.compile(r"\bin (?:1[.,'’ ]?000\b|tsd|thousand|migliaia|milliers)", re.I)
_MULTIPLIER = re.compile(r"^mult(?:iplier)?$|contract size", re.I)
# "Total Market Value" over "Accrued Interest (AI)": the second line of the title says what stands below
_ACCRUED_BELOW = re.compile(r"(?<=value )accrued (?:interest|income)\b.*", re.I)
_NAMES = re.compile(
    r"^(?:security|securities|description|fund|name|investment|holding|asset|product|position|symbol|"
    r"instrument|gattungsbezeichnung|wertpapierbezeichnung|dénomination|denominazione|titoli|company|unternehmen|"
    r"gesellschaft|anleihen?$|azienda|société|bezeichnung|titel|wertpapier|descrizione|titolo|strumento|désignation|"
    r"libellé|valeurs?$)",
    re.I,
)
# The names under one of these are single products, never an asset class or an account.
_PRODUCTS = re.compile(
    r"^(?:security|securities|funds?|holdings?|instrument|titel|wertpapiere?|fonds|titol[oi]|strumento|fond[oi]|"
    r"titres?|libellé)\b|^investments?$",
    re.I,
)
CURRENCY = re.compile(
    r"\b(?:CHF|EUR|USD|GBP|JPY|CAD|AUD|NZD|DKK|SEK|NOK|HKD|SGD|PLN|CZK|HUF|INR|IDR|CNY|ZAR|BRL|MXN|TRY|KRW|TWD|PEN|ILS|THB)\b"
)
# Printed between the name and the figures: "STK", "EUR", an ISIN
_BESIDE = re.compile(
    r"^(?:STK|Stk\.?|Stück|ANT|Anteile|Ant\.|%|\d\)|[A-Z]{2}[A-Z0-9]{9}\d|" + CURRENCY.pattern + ")$"
)
_CODED = re.compile(
    rf"(?:{CURRENCY.pattern} ?)?[-−–]?[\d.,'’ ]*(?:{CURRENCY.pattern})?"
)  # "EUR", "EUR 500", "3,20 USD"
_FOREIGN = re.compile(r"(?<=\d )US$")  # "105,72 US", a dollar price on a Canadian statement
# "£24.44XD", "USD388.83 LTPCD": how a British valuation quotes a price (ex dividend, last traded price)
_QUOTE = re.compile(r"^(?:NAV|(?:LTP|XD|CD|XK)+)$")
_QUOTED = re.compile(r"^((?:[£$€]|[A-Z]{3}) ?\d[\d,.]*) ?(?:NAV|(?:LTP|XD|CD|XK)+)$")
_PAR = re.compile(r"^(?:[A-Z]{3})?\d[\d.,/]*p? ")  # "14.44p Ordinary Shares", the second line of a name
_FOOTNOTE = re.compile(r"(?:\s*\d{1,2}[a-z]?\))+$")  # "Reply 11)"
_COUNTED = re.compile(r"^total \d+ holdings\b", re.I)  # "Total 35 holdings as of 2/29/2012" above the names
_PROSE = re.compile(r"\b(?:the|and|you|this|that|is|are|will|for|which|any)\b", re.I)
_NOT_A_TITLE = re.compile(r"\d[.,]\d+ ?%|: ?")  # "EQUITIES 1.00% of Portfolio", "CUSIP: 123456789"
# In a title: "Market value (30.06.26)", "Nominal in 1.000"
_YEAR_ONLY = re.compile(r"^(?:19|20)\d\d$")
_DATE_ONLY = re.compile(r"^\(?\d{1,2}[./]\d{1,2}[./]\d{2,4}\)?$|^1[.,'’]000$")
_LOTS = re.compile(r"\blots?\b", re.I)
# A table under one of these lists what was bought, sold or paid, not what is held.
_MOVEMENTS = re.compile(
    r"transaction|activity type|settle?ment|trade date|\bbought|\bsold|liquidation|process|"
    r"transazion|operazion|(?<!erste )buchung|movimento",
    re.I,
)
_UNREALIZED = re.compile(r"\bunreali[sz]ed\b", re.I)
_CASH = re.compile(
    r"^(?:cash|cash balance|cash at bank|cash account|total cash|cash & cash (?:equivalents|investments)|"
    r"(?:margin|short account) balance|(?:[a-z]+ ){0,3}(?:investment|income) account|"
    r"liquidität|kontokorrent|liquidità|"
    r"conto corrente|liquidités|bar(?:geld|bestand|mittel)?|guthaben(?: in [A-Z]\w+)?|"
    r"(?:solde d[’'])?encaisse)\b[^a-z]*$",
    re.I,
)
_RATE = re.compile(r"(?<![\d.,'’])\d{1,3}[.,]\d{4,6}(?![\d.,'’%]|\s?%)")
_CHANGE = re.compile(r"\bchange in$", re.I)
_ACCOUNTS = re.compile(r"\baccount (?:number|no\b)", re.I)
_DEPOSITS = re.compile(r"^(?:total )?bank deposits$", re.I)  # the sum of the cash at each bank
# not the oil company: "TotalEnergies SE", "TOTAL SA", "TOTAL CAP INTL 25/3/26"
_SUM = r"^(?:sub[- ]?|grand )?total(?!energies| S[AE]\b| cap(?:ital)? (?:intl|int\b|international|canada))"
_TOTAL = re.compile(
    rf"{_SUM}|^summe|^totale(?!nergies)|^gesamt|^(?:carried|brought) forward|^übertrag|"
    r"^(?:a )?riport(?:o|are)\b|^(?:à )?report(?:er)?\b$|"
    # "Energy Total 1,398 $68,852", but "Azioni Total" is the oil company again
    r"^[^\d|]{2,60}(?<!\bazioni )(?<!\bazione )(?<!\bactions )(?<!\baktien )"
    r"\btotale?:?(?= +(?:total count )?[$€£(-]* ?\d)",
    re.I,
)
_NOT_A_NAME = re.compile(
    rf"{_SUM}|^summe|^totale(?!nergies)|^gesamt|^purchase date|"
    r"^dividend reinvest|^original|^net |"
    r"^cusip|^acquired|^\(|^[A-Z][a-z]+ [A-Z][a-z]+: |^page|^seite|^account|^prior|^opening|^closing|^ending|"
    r"^\w?X{4,}$",
    re.I,
)
# what a statement prints under a name; never the name itself
_DETAIL = re.compile(
    r"^(?:EAI\b|est(?:\.|imated) annual|(?:current|est\.?|estimated) yield|yield\b|accrued interest|"
    r"(?:matures?|maturity|due|mat\.?|rate|coupon)\b\W*\d[\d./%,-]*)",
    re.I,
)
_CODE_LINE = re.compile(r"^(?:CUSIP|ISIN|SEDOL|Valor|WKN)\b\W*(?=\w*\d)[A-Z0-9]{5,12}\b", re.I)
# the second line of a name, which names no product by itself
_CODE_AFTER = re.compile(r" - [A-Z0-9.]{1,9}$")  # "Nomad Foods Ltd - NOMD"
_KIND = re.compile(
    r"^(?:(?:institutional|investor|retail|money market|common|preferred|ordinary|class [a-z]|premium|"
    r"service|fixed rate|fund|funds|shares?|stock|class|cd|etf|inc|plc|ltd|corp|trust)\b[ .,]*)+$",
    re.I,
)
_DATE = re.compile(
    r"^[-*]*\d{1,2}[/.]\d{1,2}[/.]\d{2,4}\b|^\d{4}-\d{2}-\d{2}\b|^(?:\d{1,2} )?[A-Z][a-z]{2} \d{1,2},? \d{4}$"
)
_CODE = re.compile(
    r"(?:CUSIP|Security Identifier|Symbol|Valor|WKN)(?: (?:No|Nr)\.?)?\s*:\s*([A-Z0-9]{2,12})", re.I
)
_CODE_LABEL = re.compile(r"\b(?:CUSIP|ISIN|Security Identifier|Symbol|Valor|WKN)\b[^:]{0,4}:", re.I)
_CODE_WORD = re.compile(r"\b(?:CUSIP|ISIN|Valor|WKN)\b")
# "Pioneer Fundamental Growth K - PFGKX", "APPLE INC (AAPL)", "Select Portfolio (RBF5657)"
_NAME_CODE = re.compile(r"(?:\s-\s([A-Z]{2,5}\d?)|\(([A-Z]{2,5}\d{0,5})\))(?=\s|$)")
# the first column of a summary: its rows are kinds of holdings ("CORPORATE BONDS"), not holdings
KINDS = re.compile(
    r"^(?:(?:security|asset|investment) (?:type|class)|asset allocation|sector|industry|"
    r"anlageklasse|anlagekategorie|classe d'actifs|tipologia|asset category)$",
    re.I,
)
_CODE_TITLE = re.compile(
    r"symbol|cusip|ticker|valor\b|valoren|\bwkn\b|(?:asset|security|fund|product) code", re.I
)
_QUALIFIER = re.compile(
    r"^(?:market|closing|opening|ending|beginning|average|avg\.?|cost|book|unit|prior|purchase|annual|total|"
    r"est\.?|estimated|adjusted|unrealized|accrued|current|amor\w*\.?|per|/|-)$",
    re.I,
)
_HELD = ("quantity", "price", "value")
CARRIED = 5  # pages a table may go on without its titles
TITLE_WORDS = 12  # a longer cell is a sentence, not one or more column titles
CODE_LINES = 7  # a code stands at most this many lines under its row
TITLE_GAP = 14.0  # points between the stacked lines of one title
OVERLAP = 1.5
THIN_SPACE = 2.5  # points between the thousands of one number
TITLE_SHIFT = 10.0  # a title may stand this far beside its figures
SIDE_GAP = 40.0  # white space between the text beside a table and the table's names
SAME_COLUMN = 6.0  # right edges of the figures of one column
ARITHMETIC_ROWS = 3  # rows that must show the same product before it names the columns
SHARE_ROWS = 4  # rows whose values must be their printed shares of one same total
SHARES_SEEN = 15  # per cent those shares add up to; the costs of a portfolio never reach it
RATE_SLACK = Decimal("0.001")  # rounding of price and value may hide at most this much of a printed rate
RATE_EXACT = Decimal("0.0001")  # how closely the exchange rates of several rows must agree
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
    amounts: list[Decimal] = field(default_factory=list)  # what the text can mean, see ``readings``
    thousands: bool = False  # the title says "in 1.000"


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
    currency: str | None = None  # of the value, when the page says it
    beside: frozenset[str] = frozenset()  # currencies the row prints without saying of what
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
            out.append(Word(_QUOTED.sub(r"\1", whole), c.bbox[0], c.bbox[2]))
            continue
        starts = [s for s, _ in c.words] + [len(c.text)]
        for (start, box), end in zip(c.words, starts[1:], strict=True):
            text = c.text[start:end].strip()
            if text and not (out and _QUOTE.match(text) and _QUOTED.match(f"{out[-1].text}{text}")):
                out.append(Word(_QUOTED.sub(r"\1", text), box[0], box[2]))
    return _grouped(out)


def _grouped(words: list[Word]) -> list[Word]:
    """ "10 496,00" printed with a thin space is one number; "12,87 12 865,00" are two."""
    out: list[Word] = []
    for w in words:
        if (
            out
            and w.x0 - out[-1].x1 < THIN_SPACE
            and re.fullmatch(r"\d{3}(?:[.,]\d\d)?", w.text)
            and re.fullmatch(r"[1-9]\d{0,2}(?: \d{3})*", out[-1].text)
        ):
            out[-1] = Word(f"{out[-1].text} {w.text}", out[-1].x0, w.x1, out[-1].top)
        else:
            out.append(w)
    return out


def _decimal_mark(rows: list[Row]) -> str | None:
    """The decimal mark of a page, from the numbers that leave no doubt ("783.469,95", "0,52"). Large amounts
    decide before short figures: a coupon in the name of a bond ("4.85") may be written the other way."""
    large: Counter[str] = Counter()
    short: Counter[str] = Counter()
    for n in (n for row in rows for n in row.numbers):
        t = re.sub(r"[^\d.,]", "", n.text)
        if _DATE_ONLY.match(n.text) or not (seps := re.findall("[.,]", t)):
            continue
        if len(set(seps)) == 2:
            large[seps[-1]] += 1
        elif re.search(r"(?:^\d+[.,]\d{1,2}|^\d{4,}[.,]\d+|^0[.,]\d+)$", t):
            short[seps[-1]] += 1
        elif len(seps) > 1:
            large["," if seps[0] == "." else "."] += 1
    for votes in (large, large + short):
        mark, count = next(iter(votes.most_common(1)), ("", 0))
        if count >= 3 and count >= 0.9 * votes.total():
            return mark
    return None


def decimal_mark(pages: Sequence[PageInfo]) -> str | None:
    """The decimal mark of a document."""
    return _decimal_mark([_row(i, ln) for p in pages for i, ln in enumerate(p.lines)])


def readings(text: str, mark: str | None = None) -> list[Decimal]:
    """The amounts a printed number can mean. "3.500" is 3.5 or 3500: ``mark``, the decimal mark of the page,
    decides; without one both stand, and the row's arithmetic has to tell them apart."""
    mark = mark or ("," if "%" in text and "," in text else "." if "%" in text else None)
    t = re.sub(r"CHF|EUR|USD|GBP|^[A-Z]{3}(?=\d)|[$£€%\s'’]|(?<=\d)[A-Za-z*]$", "", text)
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
        if re.fullmatch(r"[1-9]\d{0,2}[.,]\d{3}", t) and mark != ("." if dot else ","):
            forms = [re.sub("[.,]", "", t), *([] if mark else forms)]
            if dot and not mark:
                forms.reverse()
    else:
        forms = [t]
    try:
        return [-Decimal(f) if negative else Decimal(f) for f in forms]
    except InvalidOperation:
        return []


def _role(title: str) -> str | None:
    title = _ACCRUED_BELOW.sub("", title)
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
        if _COUNTED.match(c.text):
            out.append(Word("Holdings", c.bbox[0], c.bbox[2], c.bbox[1]))
            continue
        words = _words(Line(line.page, [c], line.engine))
        if len(words) > TITLE_WORDS or (len(words) > 3 and _PROSE.search(c.text)):
            continue
        cell: list[Word] = []
        last = ""
        for w in words:
            now = _role(cell[-1].text) if cell else None
            opens = _QUALIFIER.match(w.text) and (not _QUALIFIER.match(last) or w.text == last)
            other = _role(w.text) not in (None, now) and not _QUALIFIER.match(last)
            other = other and not (cell and _CHANGE.search(cell[-1].text))  # "Change in Value" is one title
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
        if len(words) == 1 and _PAR.match(words[0].text):
            continue
        if named == 1 and sum(bool(re.fullmatch(r"\d{1,3}(?:[,.’']?\d{3})*", w.text)) for w in words) > 1:
            continue  # "+ Accrued Interest | 154 | 0" is a row
        if amounts and not (amounts == 1 and named >= 3):  # the cash balance beside the titles
            continue
        if not named:  # a line of a title that only says "in 1.000" or a date
            if (
                blocks
                and top - last <= TITLE_GAP
                and any(_THOUSANDS.search(w.text) or _DATE_ONLY.match(w.text) for w in words)
            ):
                blocks[-1].words += words
                last = top
            continue
        if top - last <= TITLE_GAP and blocks:
            blocks[-1].words += words
        else:
            blocks.append(_Titles(top, words))
        last = top
    blocks = [b for b in blocks if any(_role(w.text) for w in b.words) and not _of_lots(b)]
    for b in blocks:
        _side_by_side(b, lines)
        _amounts(b)
        _counts(b)
    return blocks


def _counts(block: _Titles) -> None:
    """ "Holding | Security description": beside a title of its own for the names, "Holding" is how many."""
    if any(_role(w.text) == "quantity" for w in block.words):
        return
    ordered = sorted(block.words, key=lambda w: w.x0)
    for w, after in pairwise(ordered):
        if re.fullmatch(r"holdings?", w.text, re.I) and re.match(
            r"(?:security|stock|description)", after.text, re.I
        ):
            w.text = "Quantity"


def _amounts(block: _Titles) -> None:
    """ "Amount" can be a cost, a payment or what is held. It is the value in a table of
    quantities that names no other value, no date and no dividend; the figures still have to prove it."""
    titles = [w.text for w in block.words]
    if not any(_role(t) == "quantity" for t in titles) or any(
        _role(t) == "value" or re.search(r"dat[eua]|dividend", t, re.I) for t in titles
    ):
        return
    for w in block.words:
        named = re.sub(r"\bamount\b", "value", w.text, flags=re.I)
        if _role(named) == "value":
            w.text = named


def _side_by_side(block: _Titles, lines: list[Line]) -> None:
    """ "As of 6/30/2024 | As of 6/30/2025" above two equal sets of titles: the earlier set says what was held
    before, not what is held."""
    if sum(_role(w.text) == "value" for w in block.words) != 2:
        return
    for ln in reversed([x for x in lines if 0 < block.top - x.bbox[1] <= 2 * TITLE_GAP]):
        dated = [(d[-1], w) for w in _words(ln) if (d := _title_dates(w.text))]
        if len(dated) != 2 or dated[0][0] == dated[1][0]:
            continue
        sets: list[list[Word]] = [[], []]
        for w in sorted((w for w in block.words if _role(w.text) in _HELD), key=lambda w: w.x0):
            again = _role(w.text) in {_role(o.text) for o in sets[0]}
            sets[1 if again or sets[1] else 0].append(w)
        if [_role(w.text) for w in sets[0]] == [_role(w.text) for w in sets[1]]:
            for w in sets[0 if dated[0][0] < dated[1][0] else 1]:
                w.text = f"Prior {w.text}"
        return


def _of_lots(block: _Titles) -> bool:
    return any(_LOTS.search(w.text) for w in block.words)


def _movements_at(block: _Titles) -> float | None:
    """Where on the line a list of movements starts, when the block's titles name one. What is sold has no
    unrealized gain: with that title, "Trade Date" is the day of a purchase still held."""
    if any(_UNREALIZED.search(w.text) for w in block.words):
        return None
    return min((w.x0 for w in block.words if _MOVEMENTS.search(w.text)), default=None)


def _over(n: Number, block: _Titles) -> str:
    """The title of a figure's column: on each line the one that covers most of it, else, for the whole
    block, the nearest one beside it."""
    best: dict[float, tuple[float, str]] = {}
    for w in block.words:
        shared = min(w.x1, n.x1) - max(w.x0, n.x0)
        if shared > 0 and abs(w.x1 - n.x1) <= OVERLAP:  # a long price reaches under the title before its own
            shared += n.x1 - n.x0
        if shared >= -OVERLAP and shared > best.get(w.top, (-9.0, ""))[0]:
            best[w.top] = (shared, w.text)
    if not best:
        near = [(max(w.x0 - n.x1, n.x0 - w.x1), w.text) for w in block.words if _role(w.text)]
        return next((text for gap, text in sorted(near) if gap <= TITLE_SHIFT), "")
    texts = [text for _, (_, text) in sorted(best.items())]
    # "Kurs" over "Kursdatum": the date stands on the second line of the row
    title = " ".join([t for t in texts if not re.fullmatch(r"\w+datum", t)] or texts)
    return re.sub(r"(?<=[a-zà-ÿ])- (?=[a-zà-ÿ])", "", title)  # "Nomi-" over "nale"


def _title_dates(title: str) -> list[str]:
    return printed_dates(re.sub(r"\b(\d{1,2}[./]\d{1,2}[./])(\d\d)\b(?!\d)", r"\g<1>20\2", title))


def _latest(row: Row, titles: dict[int, str]) -> None:
    """ "Balance on 1/1/26" beside "Balance on 3/31/26": only the later one is the value. Nor is the book
    value, beside a market value."""
    values = [n for n in row.numbers if n.role == "value"]
    if any(_AT_MARKET.search(titles[id(n)]) for n in values):
        for n in values:
            if _AT_BOOK.search(titles[id(n)]) and not _AT_MARKET.search(titles[id(n)]):
                n.role = "other"
    for role in ("value", "quantity"):
        dated = [(d, n) for n in row.numbers if n.role == role and (d := _title_dates(titles[id(n)]))]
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
            if not role and _NAMES.match(title):
                break  # "100,000.00 ENGIE 7%" under "Holding": the quantity stands before the name
            if not role and title and any(_role(w.text) == "value" for w in block.words):
                role = "other"  # the table names this column, and not as one of ours
            if not role:
                continue
            start = _movements_at(block)
            n.role = "other" if start is not None and start <= n.x1 else role
            n.thousands = any(_THOUSANDS.search(w.text) for w in block.words)
            if n.role == "value":
                source = block
            titles[id(n)] = title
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
    cells = [Word(_QUOTED.sub(r"\1", c.text), c.bbox[0], c.bbox[2]) for c in line.cells]
    return Row(index, line.bbox[1], numbers, words, cells)


def _close(a: Decimal, b: Decimal) -> bool:
    return b != 0 and abs(a - b) <= max(abs(b) * Decimal("0.005"), Decimal("0.02"))


def _proven(row: Row) -> _Proof | None:
    """(value, quantity, price, proof) when the row's own figures prove the value."""
    by = {
        r: [n for n in row.numbers if n.role == r]
        for r in ("quantity", "price", "value", "multiplier", "accrual")
    }
    extra = [Decimal(0), *(a for n in by["accrual"] for a in n.amounts)]
    times = [Decimal(1), Decimal("0.01"), *(m for n in by["multiplier"] for m in n.amounts)]
    if any(n.thousands for n in by["quantity"]):
        times.append(Decimal(10))  # a face value in thousands at a price per 100
    for v in by["value"]:
        plain = len(re.sub(r"\D", "", v.text)) < 3  # "2 x 2 = 4" proves nothing
        fits: dict[tuple[Decimal, Decimal, Decimal], None] = {}
        for value, qn, pn in product(v.amounts, by["quantity"], by["price"]):
            for q, p, t, a in product(qn.amounts, pn.amounts, times, extra):
                if not plain and pn.text != "1" and _close(q * p * t + a, value):
                    fits[value, q * 1000 if t == 10 and qn.thousands else q, p] = None
        if fits:
            value, quantity, price = next(iter(fits))
            if len({v for v, _, _ in fits}) > 1:
                continue
            # "1.352 x 169.050" fits as 1352 x 169.05 and as 1.352 x 169050: then neither is shown
            same = len({(q, p) for _, q, p in fits}) == 1
            return value, quantity if same else None, price if same else None, "product"
        for value, q in product(v.amounts, (q for n in by["quantity"] for q in n.amounts)):
            if value and not by["price"] and "." in str(value) and abs(q - value) <= Decimal("0.01"):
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
            for a, b, c in product(q.amounts, p.amounts, v.amounts):
                gap = abs(a) * slack[1] + abs(b) * slack[0]
                if not (a and b):
                    continue
                if any(
                    abs(a * b * t - c) <= gap * t + _unit(v.text) and gap * t < abs(c) / 200
                    for t in (1, Decimal("0.01"))
                ):
                    found.append((q, p, v))
                    break
    return found


def _summed(group: list[tuple[Row, tuple[Number, Number, Number]]], printed: list[Number]) -> bool:
    """The values of a group add up to a figure printed off its rows, give or take their rounding."""
    values = {r.line: trio[2] for r, trio in group}
    total = sum((v.amounts[0] for v in values.values()), Decimal(0))
    slack = sum((_unit(v.text) for v in values.values()), Decimal(0))
    own = {id(n) for r, _ in group for n in r.numbers}
    return any(id(n) not in own and any(abs(a - total) <= slack for a in n.amounts) for n in printed)


def _by_arithmetic(rows: list[Row], printed: list[Number]) -> list[Row]:
    """Rows whose titles say too little: when one same column is the product of two others on several rows,
    the figures name the columns themselves. Of two readings that disagree (cost and market value) the one
    whose values add up to a figure printed elsewhere on the page stands, else neither. Sets the roles and
    returns the rows."""
    shapes: dict[tuple[tuple[int, int], ...], list[tuple[Row, tuple[Number, Number, Number]]]] = {}
    for row in rows:
        for trio in _products(row):
            for key, group in shapes.items():
                # "GBP 99.96" under "GBP 147.38" begins, not ends, where it does
                if all(
                    min(abs(n.x1 - x1), abs(n.x0 - x0)) <= SAME_COLUMN
                    for n, (x0, x1) in zip(trio, key, strict=True)
                ):
                    group.append((row, trio))
                    break
            else:
                shapes[tuple((round(n.x0), round(n.x1)) for n in trio)] = [(row, trio)]
    groups = [g for g in shapes.values() if len({r.line for r, _ in g}) >= ARITHMETIC_ROWS]
    done: list[Row] = []
    for i, g in enumerate(groups):
        mine = {r.line: trio[2].amounts for r, trio in g}
        rivals = [
            (j, o)
            for j, o in enumerate(groups)
            if j != i and any(mine.get(r.line, trio[2].amounts) != trio[2].amounts for r, trio in o)
        ]
        # the same value printed twice, in the table's currency and in the portfolio's, is one reading
        if any(
            j < i and mine.keys() & {r.line for r, _ in o}
            for j, o in enumerate(groups)
            if (j, o) not in rivals
        ):
            continue
        if rivals and (not _summed(g, printed) or any(_summed(o, printed) for _, o in rivals)):
            continue
        for row, trio in g:
            for n in row.numbers:
                n.role = "other"
            for n, role in zip(trio, ("quantity", "price", "value"), strict=True):
                n.role = role
            done.append(row)
    return done


def _by_shares(rows: list[Row]) -> dict[int, Decimal]:
    """Rows whose values are the printed shares of one same total ("228.555,60" is 0,40 % of the fund). This
    proves a value beside a price in another currency, or without any price. Returns line -> share."""
    columns: dict[tuple[int, int], list[tuple[Row, Number, Decimal]]] = {}
    for row in rows:
        titled = [n for n in row.numbers if n.role == "value"]
        for v in titled or [n for n in row.numbers if n.role is None and "%" not in n.text]:
            if len(re.sub(r"\D", "", v.text)) < 4 or not v.amounts or v.amounts[0] <= 0:
                continue
            for n in row.numbers:
                if n is v or n.role not in (None, "other") or not n.amounts or not 0 < n.amounts[0] < 100:
                    continue
                key = next(
                    (
                        k
                        for k in columns
                        if abs(v.x1 - k[0]) <= SAME_COLUMN and abs(n.x1 - k[1]) <= SAME_COLUMN
                    ),
                    (round(v.x1), round(n.x1)),
                )
                columns.setdefault(key, []).append((row, v, n.amounts[0]))
    best: list[tuple[Row, Number, Decimal, Decimal]] = []
    for column in columns.values():
        # The largest shares are printed most exactly: the total they agree on is the one to test.
        clear = sorted((c for c in column if len(c[1].amounts) == 1), key=lambda c: -c[2])
        if not clear:
            continue
        total = median(v.amounts[0] / share for _, v, share in clear[: max(SHARE_ROWS, len(clear) // 3)])
        fit = [
            (row, v, share, a)
            for row, v, share in column
            for a in v.amounts
            if abs(a / total - share) <= Decimal("0.011")
        ]
        if len(fit) >= SHARE_ROWS and len(fit) >= 0.9 * len(column) and len(fit) > len(best):
            best = fit
    if sum(share for _, _, share, _ in best) < SHARES_SEEN:
        return {}
    for _, v, _, amount in best:
        v.role, v.amounts = "value", [amount]
    return {row.line: share for row, _, share, _ in best}


def _in_thousands(row: Row, quantity: Number) -> int | None:
    """The factor of a quantity titled "in 1.000": "EUR 500" is a face value, "STK 500" is not."""
    if not quantity.thousands:
        return 1
    unit = next((w.text for w in reversed(row.words) if w.x1 <= quantity.x0), "")
    return (1000 if CURRENCY.fullmatch(unit) else 1) if unit else None


def printed_rates(pages: Sequence[PageInfo]) -> list[Number]:
    """What may be exchange rates in a document: "8.7226", "1.1182"."""
    found = {m.group() for p in pages for ln in p.lines for m in _RATE.finditer(ln.text)}
    return [Number(t, 0.0, 0.0, amounts=[Decimal(t.replace(",", "."))]) for t in sorted(found)]


def _at_printed_rate(q: Decimal, p: Number, v: Number, rates: Sequence[Number]) -> bool:
    """Whether quantity x price is the value times, or divided by, a printed rate, to the last digit."""
    price, value = p.amounts[0], v.amounts[0]
    slack = _unit(p.text) / price + _unit(v.text) / value
    ratios = [q * price * per / value for per in (1, Decimal("0.01"))]
    return slack < RATE_SLACK and any(
        abs(ratio / rate - 1) <= slack + _unit(r.text) / r.amounts[0]
        for r in rates
        if r.amounts[0] and r.amounts[0] != 1
        for rate in (r.amounts[0], 1 / r.amounts[0])
        for ratio in ratios
    )


def _by_rate(rows: list[Row], rates: Sequence[Number], page: list[Row]) -> dict[int, _Proof]:
    """Rows priced in another currency: quantity x price is the value times an exchange rate the document
    prints (``rates``), or times one same rate, to the last digit, on at least three rows that print the same
    currency."""
    groups: dict[str, list[tuple[Row, Decimal, Decimal, Decimal, Decimal]]] = {}
    out: dict[int, _Proof] = {}
    for row in rows:
        by = [[n for n in row.numbers if n.role == role] for role in ("value", "quantity", "price")]
        first = row.numbers[0] if row.numbers and row.numbers[0].x0 == row.words[0].x0 else None
        if not by[1] and first and first.role is None:  # "74,517.00 SONIC HEALTHCARE LTD" under "Holding"
            by[1] = [first]
        codes = _codes(row) | {"USD" for c in row.cells if _FOREIGN.search(c.text)}
        codes |= {a.text for a, b in pairwise(row.words) if CURRENCY.fullmatch(a.text) and _is_amount(b)}
        if len(codes) != 1 or any(len(ns) != 1 or len(ns[0].amounts) != 1 for ns in by):
            continue
        v, q, p = (ns[0].amounts[0] for ns in by)
        q *= _in_thousands(row, by[1][0]) or 0
        if v > 0 and q > 0 and p > 0:
            # "152.63" under a price in yen: with fewer digits it counts only there
            under = [
                n
                for r in page[row.line + 1 : row.line + 3]
                for n in r.numbers
                if n.amounts and "%" not in n.text and abs(n.x1 - by[2][0].x1) <= SAME_COLUMN
            ]
            if _at_printed_rate(q, by[2][0], by[0][0], [*rates, *under]):
                by[1][0].role = "quantity"
                out[row.line] = (v, q, p, "rate")
            groups.setdefault(codes.pop(), []).append((row, v, q, p, q * p / v))
    for group in groups.values():
        rate = median(r for *_, r in group)
        fit = [(row, v, q, p) for row, v, q, p, r in group if abs(r / rate - 1) <= RATE_EXACT]
        if len(fit) >= ARITHMETIC_ROWS:
            out |= {row.line: (v, q, p, "rate") for row, v, q, p in fit}
    return out


def _by_title(row: Row) -> _Proof | None:
    """A row whose value its share proves: quantity and price are what the titles say, when that is clear. A
    group of holdings prints no quantity; a list without quantities is judged as a list (``_listed``)."""
    by = {r: [n for n in row.numbers if n.role == r] for r in ("quantity", "price", "value")}
    if not by["quantity"]:
        return None
    clear = {
        r: ns[0].amounts[0] if len(ns) == 1 and len(ns[0].amounts) == 1 else None for r, ns in by.items()
    }
    q, scale = clear["quantity"], _in_thousands(row, by["quantity"][0])
    q = q * scale if q is not None and scale else None
    return by["value"][0].amounts[0], q, clear["price"], "share"


def _codes(row: Row) -> set[str]:
    """The currencies printed with the figures of a row, not inside a name."""
    texts = [re.sub(r"^([A-Z]{3})(?=\d)", r"\1 ", c.text) for c in row.cells]  # "USD388.83"
    return {m.group() for t in texts if _CODED.fullmatch(t) for m in CURRENCY.finditer(t)}


def _joined(words: list[Word]) -> str:
    text = " ".join(w.text for w in words)
    return re.sub(r"^[^\w(]+|\s[$£€]$", "", _CODE_LABEL.split(text)[0].strip()).strip()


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
    near = sorted((w for w in words[:label] if w.x1 <= right + OVERLAP), key=lambda w: -w.x0)
    while len(near) > 1 and _BESIDE.match(near[0].text) and re.search(r"[^\W\d_]{2}", near[1].text):
        near.pop(0)
    for w in near:
        if out and out[-1].x0 - w.x1 > SIDE_GAP:
            break
        out.append(w)
    return _joined(out[::-1])


def _is_name(text: str) -> bool:
    letters = [len(t) == 1 for t in text.split()]
    if len(letters) >= 6 and sum(letters) * 2 > len(letters):  # "S ta b le V a l u e": unreadable print
        return False
    return bool(
        re.search(r"[^\W\d_]{3}|\b[A-Z]{2}\b|^[A-Z] \d.*\d/\d", text)  # "F 7.72 05/17/10"
        and not _NOT_A_NAME.search(text)
        and not _DATE.match(text)
    )


def _code(name: str, texts: list[str], column: str | None = None) -> str | None:
    """The product code printed with a row: a CUSIP or security number before a ticker."""
    found = [m.group(1) for t in texts for m in _CODE.finditer(t)]
    if number := next((c for c in reversed(found) if any(ch.isdigit() for ch in c)), None):
        return number
    inside = [
        g
        for t in (name, *texts)
        for m in _NAME_CODE.finditer(t)
        for g in m.groups()
        if g and not CURRENCY.match(g)
    ]
    return next(iter([*filter(None, [column]), *inside, *found]), None)


def is_cusip(text: str) -> bool:
    """A nine-character American security number with a right check digit."""
    if not re.fullmatch(r"(?=\w*\d)[0-9A-Z]{8}\d", text):
        return False
    doubled = (int(ch, 36) * (1 + i % 2) for i, ch in enumerate(text[:8]))
    return (10 - sum(n // 10 + n % 10 for n in doubled) % 10) % 10 == int(text[8])


def _carried(before: Sequence[PageInfo]) -> list[_Titles]:
    """The last titles on the pages before, for a table that goes on without repeating them."""
    last: list[_Titles] = []
    for page in reversed(before[-CARRIED:]):
        if last := _titles(page.lines)[-1:]:
            break
    return [_Titles(-TITLE_GAP, b.words) for b in last if {"value"} <= {_role(w.text) for w in b.words}]


class _Page:
    def __init__(
        self, page: PageInfo, carried: Sequence[_Titles] = (), titles: Sequence[_Titles] | None = None
    ):
        """``carried``: used when the page prints no titles. ``titles``: used in place of the printed ones."""
        self.lines = page.lines
        self.titles = list(titles) if titles is not None else _titles(page.lines) or list(carried)
        self.tops = [t.top for t in self.titles]
        self.rows = [_row(i, ln) for i, ln in enumerate(page.lines)]
        mark = _decimal_mark(self.rows) or page.mark
        for n in (n for row in self.rows for n in row.numbers):
            n.amounts = readings(n.text, mark)

        for row in self.rows:
            self._count_first(row, mark)

    def _count_first(self, row: Row, mark: str | None) -> None:
        """ "750 Deutsche Bank": where the first title of the table names the quantity, the whole number that
        opens a row is one, not a part of the name."""
        first = row.words[0] if len(row.words) > 1 else None
        if first is None or not re.fullmatch(r"\d[\d .,'’]*", first.text):
            return
        if any(n.x0 == first.x0 for n in row.numbers) or not (above := self.above(row)):
            return
        title = min(above[-1].words, key=lambda w: w.x0)
        named = [w for w in above[-1].words if w.x0 < title.x0 + COLUMN_GAP and _role(w.text) == "quantity"]
        if named and title.x0 - TITLE_SHIFT <= first.x0 <= max(w.x1 for w in named):
            row.numbers = [n for n in row.numbers if n.x0 != row.words[1].x0]  # "60 3M"
            row.numbers.insert(0, Number(first.text, first.x0, first.x1, amounts=readings(first.text, mark)))

    def above(self, row: Row) -> list[_Titles]:
        return self.titles[: bisect_right(self.tops, row.top - 1)]

    def moves(self, row: Row) -> bool:
        above = self.above(row)
        return bool(above) and _movements_at(above[-1]) is not None

    def kinds(self, row: Row) -> bool:
        """Whether the row names a kind of holdings: what stands under a title like "Security Type", with no
        title for the holdings themselves beside it."""
        words = above[-1].words if (above := self.above(row)) else []
        kind = next((w for w in words if KINDS.match(w.text)), None)
        if kind is None or any(_NAMES.match(w.text) and not KINDS.match(w.text) for w in words):
            return False
        before = max((w for w in words if w.x1 < kind.x0), key=lambda w: w.x1, default=None)
        if before and not _NUMBER.match(before.text):
            return False  # "Code | Industry"; but a figure there ends a table beside this one
        if _TOTAL.match(self.lines[row.line].text) or (row.numbers and self.code_column(row, above[-1])):
            return False  # "Energy | XOM | 1,398": the first row of a sector names a holding too
        return any(abs(w.x0 - kind.x0) <= NAME_SHIFT for w in row.words)

    def currency(self, row: Row, value: Number, block: _Titles, proof: str) -> str | None:
        """The currency of a value: the one its title names ("Kurswert in EUR"), else the one on the row, else
        the heading above ("HKD" on a line of its own). A price in CAD says nothing about a value that is not
        quantity x price."""
        if title := CURRENCY.search(_over(value, block)):
            return title.group()
        printed = _codes(row)
        if printed:
            return printed.pop() if len(printed) == 1 and proof in ("product", "unit_price", "cash") else None
        above = (self.rows[i].words for i in range(row.line - 1, -1, -1))
        return next((w[0].text for w in above if len(w) == 1 and CURRENCY.fullmatch(w[0].text)), None)

    def left(self, block: _Titles, right: float) -> float | None:
        """Left edge of the table: its title for the names, when it has one."""
        titles = [w for w in block.words if _NAMES.match(w.text) and w.x1 < right]
        named = [w for w in titles if not _CODE_TITLE.match(w.text)]  # "Asset code | Asset name"
        left = min((w.x0 for w in named or titles), default=None)
        if left is None:
            return None
        # A title centred over its column: the names stand where most rows of the table begin.
        rows = [
            r
            for r in self.rows
            if (over := self.above(r))
            and over[-1] is block
            and any(n.role == "value" for n in r.numbers)
            and not is_valid_isin(r.words[0].text)
        ]
        under = sum(any(abs(w.x0 - left) <= OVERLAP for w in r.words) for r in rows)
        first, count = next(iter(Counter(round(r.words[0].x0) for r in rows).most_common(1)), (0, 0))
        centred = first < left - NAME_SHIFT and 2 * under < len(rows)
        return first if centred and count >= max(ARITHMETIC_ROWS, 0.6 * len(rows)) else left

    def code_column(self, row: Row, block: _Titles) -> str | None:
        """The code in a column of its own ("SYMBOL/CUSIP")."""
        figures = sorted(n.x0 for n in row.numbers if n.role in ("quantity", "price", "value"))
        if not figures:
            return None
        opens = len(figures) > 1 and figures[0] == row.words[0].x0  # the quantity stands before the code
        first = figures[1 if opens else 0]
        titles = [w for w in block.words if _role(w.text) == "code" and w.x0 < first]
        return next(
            (
                w.text
                for t in titles
                for w in row.words
                if w.x0 <= t.x1
                and w.x1 >= t.x0
                and all(max(w.x0 - o.x1, o.x0 - w.x1) > COLUMN_GAP for o in row.words if o is not w)
                and re.fullmatch(r"[A-Z0-9]{1,12}(?:\.[A-Z]{1,3}|/\d+)?", w.text)
            ),
            None,
        )

    def code_below(self, row: Row) -> str | None:
        """The code on a line of its own under a holding's row, above the next row of figures."""
        for r in self.rows[row.line + 1 : row.line + 1 + CODE_LINES]:
            if {"quantity", "value"} <= {n.role for n in r.numbers} or _TOTAL.match(self.lines[r.line].text):
                return None
            if m := _CODE.match(self.lines[r.line].text):
                return m.group(1)
            if code := next((w.text for w in r.words[:1] if is_cusip(w.text)), None):
                return code
        return None

    def _to_code(self, row: Row, name: str, left: float, right: float) -> str:
        """``name`` with the lines under it, when they end at the product's code."""
        more: list[str] = []
        for r in self.rows[row.line + 1 : row.line + 1 + CODE_LINES]:
            text = _name_at(r.words, right, left)
            if is_cusip(text) or is_valid_isin(text):
                return " ".join([name, *more])
            if not _is_name(text) or any(n.x0 >= right for n in r.numbers):
                break
            more.append(text)
        return name

    def _over(self, row: Row, block: _Titles, stop: int, right: float, left: float | None) -> str:
        """The name of a holding whose figures stand on the last of its lines, under its code and yield."""
        # a first name close under the titles may have been taken for one of them
        tops = [w.top for w in block.words if _role(w.text)]
        titles = max((t for t in tops if tops.count(t) > 1), default=0.0) if block.top > 0 else 0.0
        out: list[str] = []
        below = row
        for r in reversed(self.rows[stop + 1 : row.line]):
            text = _name_at(r.words, right, left)
            figures = any(n.role in _HELD and n.x0 >= right for n in r.numbers)
            if below.top - r.top > TITLE_GAP or r.top <= titles or figures or not text:
                break
            out.append(text)
            below = r
        out.reverse()
        ends = next((i for i, t in enumerate(out) if i and re.match(r"accrued|EAI\b", t, re.I)), len(out))
        coded = next((i for i, t in enumerate(out) if _CODE_LINE.match(t)), ends)
        kept = out[: min(ends, coded)]
        return " ".join(kept) if kept and _is_name(kept[0]) and not _DETAIL.match(kept[0]) else ""

    def name(self, row: Row, block: _Titles, stop: int) -> tuple[str, list[str]]:
        """(name, texts printed for the row). ``stop``: line of the holding before this row."""
        figures = [n for n in row.numbers if n.role in ("quantity", "price", "value")]
        left = self.left(block, min(n.x0 for n in figures))
        opens = figures[0] if len(figures) > 1 and figures[0].x0 == row.words[0].x0 else None
        if (
            opens
            and (left is None or left > opens.x0)
            and (after := next((w for w in row.words[1:] if w.x0 < figures[1].x0), None))
        ):
            # "350 | NFLX | NETFLIX INC": the title of the names stands over the third column
            named = [
                w.x0
                for w in block.words
                if _NAMES.match(w.text) and not _CODE_TITLE.match(w.text) and after.x0 < w.x0 < figures[1].x0
            ]
            beside = [w for w in row.words[1:] if w.x0 < figures[1].x0]
            at = next((w for w in beside if named and abs(w.x0 - min(named)) <= NAME_SHIFT), None)
            # "Symbol | Security", both centred over their columns: the second word is the name
            symbol = any(_CODE_TITLE.match(w.text) and w.x0 < max(named, default=0.0) for w in block.words)
            after = at or (beside[1] if symbol and len(beside) > 1 and beside[1].x0 < max(named) else after)
            text = _name_at(row.words[1:], figures[1].x0, after.x0)  # "750 Deutsche Bank"
            name = _FOOTNOTE.sub("", text)
            coded = name[:1].isalpha() and ISIN_RE.search(self.lines[row.line].text)  # "Do & Co"
            if (_is_name(name) or coded) and not CURRENCY.fullmatch(name):
                return self._to_code(row, name, after.x0, figures[1].x0), [self.lines[row.line].text]
        right, last = min(n.x0 for n in figures), max(n.x0 for n in figures)
        if left is not None and any(w.x0 == left and _CODE_TITLE.match(w.text) for w in block.words):
            before = [w.x0 for w in row.words if left - 2 * SIDE_GAP < w.x0 < left - OVERLAP]
            left = min(
                before, default=left
            )  # names without a title before the codes, or codes that start left of theirs
        wide = max(right, (left or 0) + 150)  # a name on a line of its own may run over the figures' columns
        texts = [ln.text for ln in self.lines]
        below: list[tuple[Row, str]] = []
        for r in self.rows[row.line + 1 : row.line + 5]:
            step = r.top - (below[-1][0].top if below else row.top)
            if len(below) > 1 and step > 1.3 * (below[1][0].top - below[0][0].top):
                break  # the white space before the next holding
            if any(
                right <= n.x0 <= last
                and re.search(r"[.,]\d\d(?!.*%)", n.text)
                and not _DATE_ONLY.match(n.text)
                for n in r.numbers
            ) or not (t := _name_at(r.words, wide, left)):
                break
            below.append((r, t))
        after = [texts[r.line] for r, _ in below]
        taken = {n.x0 for n in row.numbers if n.role not in (None, "code") and re.search(r"\d[.,]\d", n.text)}
        # "F 7.72 05/17/30": a coupon printed inside the name is not a column
        taken -= {b.x0 for a, b in pairwise(row.words) if b.x1 < right and b.x0 - a.x1 < COLUMN_GAP}
        own = _name_at([w for w in row.words if w.x0 not in taken], right, left)
        if own.count("(") > own.count(")") and below and row.line - 1 > stop:  # one cell over three lines
            text = _name_at(self.rows[row.line - 1].words, wide, left)
            if _is_name(text) and below[0][1].endswith(")"):
                whole = re.sub(r"(?<=\d-) (?=\d)", "", f"{text} {own} {below[0][1]}")
                return whole, [texts[row.line], *after]
        if (_DETAIL.match(own) or _CODE_LINE.match(own)) and (
            name := self._over(row, block, stop, wide, left)
        ):
            return name, [texts[row.line], *texts[stop + 1 : row.line]]
        if _is_name(own):
            # A name over several lines ends at the line with the product's code.
            coded = next((i for i, (_, t) in enumerate(below) if _CODE_WORD.search(t) or is_cusip(t)), 0)
            return " ".join([own, *(t for _, t in below[:coded])]), [texts[row.line], *after]
        if below and is_valid_isin(own) and _is_name(below[0][1]):
            return below[0][1], [texts[row.line], *after]  # "ISIN" over "Name" in one column
        if left is not None and re.fullmatch(r"(?=\D*\d)[A-Z0-9]{3,12}", own):
            return own, [texts[row.line], *after]  # a list of codes only: "912828HK9"
        under = max(w.top for w in block.words) if block.words and block.top > 0 else block.top
        above = [
            (r, t)
            for r in self.rows[stop + 1 : row.line]
            # a row with a quantity and a value of its own is another holding, one that was not proven
            if r.top > under
            and not {"quantity", "value"} <= {n.role for n in r.numbers}
            and _is_name(t := _name_at(r.words, wide, left))
        ]
        if not above:  # names centred in their column start left of its title
            own = _name_at([w for w in row.words if w.x0 not in taken and len(w.text) > 1], right, None)
            whole = _is_name(own) and not re.match(r"[a-z]{1,3} ", own)  # "ta le Va": scattered letters
            return (own, [texts[row.line], *after]) if whole else ("", [])
        if not own and _is_name(below[0][1] if below else "") and _CODE_WORD.search(" ".join(after)):
            if row.top - above[-1][0].top > 2 * (below[0][0].top - row.top):
                return below[0][1], [texts[row.line], *after]  # figures centred on a name and its code
        # The line that also prints the product's code names it; otherwise the nearest line does.
        r, name = next(((r, t) for r, t in above if _CODE.search(texts[r.line])), above[-1])
        if below and not own and row.top - r.top < 6 and below[0][0].top - row.top < 6:
            name = f"{name} {below[0][1]}"  # "Avantis Emerging Markets Equity" / figures / "ETF"
        before = next((t for a, t in reversed(above) if a.line == r.line - 1), None)
        if before and (_KIND.match(name) or _DETAIL.match(name)) and not _DETAIL.match(before):
            name = f"{before} {name}"  # "UBS SELECT GOVERNMENT" / "INSTITUTIONAL FUND" / figures
        elif before and (code := _CODE_AFTER.search(before)) and not _CODE_AFTER.search(name):
            name = f"{before[: code.start()]} {name}"  # "Sap SE Spon Adr - SAP" / "Repstg 1 Ord Sh" / figures
        printed = texts[r.line : row.line + 1]
        # with the code printed above the figures, the code below them is the next product's
        return name, printed if any(_CODE.search(t) for t in printed) else [*printed, *after]


def _listed(
    block: _Titles, rows: list[tuple[Row, str, Decimal]], shares: dict[int, Decimal], coded: set[int]
) -> list[tuple[Row, str, Decimal]]:
    """The products of a list that prints only a balance each. The list proves them when they add up to its
    printed subtotals, or when every balance is the printed share of one same total. A row with fewer
    figures than the others is a subtotal."""
    roles = {_role(w.text) for w in block.words}
    products = "quantity" in roles or any(
        _PRODUCTS.match(w.text) and _role(w.text) in (None, "code") for w in block.words
    )
    if "price" in roles or not (products or len(coded) >= 3):
        return []
    if not products:  # "Type | Description | Ticker": the rows with a code are products, the others groups
        rows = [r for r in rows if r[0].line in coded or not r[1]]
    # "at 31 December 2023" in a sentence is no balance
    rows = [r for r in rows if not (len(r[0].numbers) == 1 and _YEAR_ONLY.match(r[0].numbers[0].text))]
    named = [r for r in rows if r[1]]
    if not named:
        return []
    usual = max((len(r.numbers) for r, _, _ in named), key=[len(r.numbers) for r, _, _ in named].count)
    shared = [r for r in named if r[0].line in shares]
    if sum(shares[r.line] for r, _, _ in shared) > 101:  # groups of holdings are listed beside their members
        shared = [r for r in shared if r[0].line in coded]
    single = [r for r in named if len(r[0].numbers) >= usual or r in shared]
    # In a table with quantities, a row without one is a group of holdings.
    if "quantity" not in roles and len(shared) >= 0.9 * len(single) and len(shared) >= 3:
        return shared
    totals = []
    for row, _, value in single:
        share = next((n for n in row.numbers if "%" in n.text), None)
        if share and (pct := share.amounts) and pct[0]:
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
    alone: list[tuple[Row, str, Decimal]] = []  # a section of one: proven once other sections are
    before = rows[0][2] if rows and not rows[0][1] else Decimal(0)  # "Brought forward", above the first row
    for r in rows:
        if len(acc_rows) == 1 and not r[1] and acc_rows[0][2] == r[2]:
            alone += acc_rows
        added = sum((a[2] for a in acc_rows), Decimal(0))
        if len(acc_rows) >= 2 and (_close(added, r[2]) or _close(added + before, r[2])):
            kept += acc_rows
            acc_rows = []
        elif not r[1]:  # a printed total that the rows above do not reach
            acc_rows = []
        else:
            acc_rows.append(r)
    return kept + alone if kept else []


def _is_lot(h: Holding, parent: Holding) -> bool:
    """A purchase lot repeats, with its date, part of the holding right above it."""
    if h.code and parent.code and h.code != parent.code:
        return False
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
        if "value" not in by_place and (first := _first_titles(above[-1])):
            for n in row.numbers:
                n.role = None
            block = _assign(row, [first])
            return block, _proven(row) if block else None
    return block, got


def _first_titles(block: _Titles) -> _Titles | None:
    """The first line of titles alone, when it names quantity, price and value: "Market Price" over "Forex
    Rate" over "Yield" are the titles of the three lines each holding takes."""
    first = [w for w in block.words if w.top == block.words[0].top]
    roles = [_role(w.text) for w in first]
    whole = len(first) < len(block.words) and all(roles.count(r) == 1 for r in _HELD)
    return _Titles(block.top, first) if whole else None


def read_page(page: PageInfo, before: Sequence[PageInfo] = (), rates: Sequence[Number] = ()) -> list[Holding]:
    """The holdings a page proves, top to bottom. ``before``: the pages before it in the document, whose last
    titles count where the page has none and proves nothing by itself. ``rates``: ``printed_rates`` of the
    document."""
    p = _Page(page)
    if (out := _read(p, rates)) or p.titles or not (carried := _carried(before)):
        return out
    p = _Page(page, carried)
    out = _read(p, rates)
    # below "Quantity | Cost | Value" a list of single amounts is another table
    counted = any(_role(w.text) in ("quantity", "price") for w in carried[0].words)
    single = all(sum(not _DATE_ONLY.match(n.text) for n in p.rows[h.line].numbers) < 2 for h in out)
    return [] if counted and single else out


def kind_lines(page: PageInfo) -> set[int]:
    """The lines that sum up a kind of holdings, see ``_Page.kinds``."""
    if not any(KINDS.match(c.text) for ln in page.lines for c in ln.cells):
        return set()
    p = _Page(page)
    for row in p.rows:
        _by_titles(row, p.above(row))  # names the figures: a code stands before them
    return {row.line for row in p.rows if p.kinds(row)}


def _read(p: _Page, rates: Sequence[Number] = ()) -> list[Holding]:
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
    proven = {r.line: r for r in _by_arithmetic(free, [n for r in p.rows for n in r.numbers])}
    shares = _by_shares([r for r in p.rows if p.above(r) and not p.moves(r)])
    rated = _by_rate(
        [row for row, block, got in read if block and got is None and not p.moves(row)], rates, p.rows
    )
    for row, block, got in read:
        if row.line in proven:
            block, got = (p.above(row) or [_Titles(row.top - TITLE_GAP)])[-1], _proven(row)
        elif got is None and row.line in rated:
            got = rated[row.line]
        elif got is None and row.line in shares:
            block = block or p.above(row)[-1]
            got = _by_title(row)
        if block is None or p.kinds(row):
            continue
        printed = next(n for n in row.numbers if n.role == "value")
        if _TOTAL.match(p.lines[row.line].text) and (total := next(iter(printed.amounts), None)):
            balances.setdefault(id(block), (block, []))[1].append((row, "", total))
            continue
        name, texts = p.name(row, block, stop)
        if not name:  # the names are in a font nobody can read, or the ticker is the only name: "V"
            name = p.code_column(row, block) or ""
        if not name:
            continue
        if got is None:
            value = next(iter(printed.amounts), None)
            if value and _CASH.match(name):
                ccy = p.currency(row, printed, block, "cash")
                cash.append(
                    Holding(name, value, row.line, "cash", symbol=_symbol(printed.text), currency=ccy)
                )
                balances.setdefault(id(block), (block, []))[1].append((row, name, value))
                stop = row.line
            elif value and name in p.lines[row.line].text and not any(n.role == "price" for n in row.numbers):
                balances.setdefault(id(block), (block, []))[1].append((row, name, value))
            continue
        value, quantity, price, proof = got
        joined = " ".join(texts)
        code = _code(name, texts, p.code_column(row, block))
        if not any(ch.isdigit() for ch in code or ""):  # "- INST" in a name looks like a ticker
            code = p.code_below(row) or code
        h = Holding(
            name,
            value,
            row.line,
            proof,
            quantity,
            price,
            code=code,
            isin=next((i for i in ISIN_RE.findall(joined) if is_valid_isin(i)), None),
            symbol=_symbol(printed.text),
            currency=p.currency(row, printed, block, proof),
            dated=any(_DATE.match(w.text.strip(",")) for w in row.words),
        )
        stop = row.line
        same = (o for o in out[-1:] if (o.value, o.quantity, o.price) == (value, quantity, price))
        if price and not h.code and any(o.currency == h.currency for o in same):
            continue  # the subtotal of a group of one
        if not (out and _is_lot(h, next((o for o in reversed(out) if not o.dated), h))):
            out.append(h)
    for block, rows in balances.values():
        if any(_ACCOUNTS.search(w.text) for w in block.words):
            continue  # an overview of accounts: their holdings are listed elsewhere
        for row, name, value in _listed(
            block, rows, shares, {r.line for r, _, _ in rows if p.code_column(r, block)}
        ):
            if any(c.line == row.line for c in cash):
                continue  # it was only needed for the sum
            text = p.lines[row.line].text
            printed = next(n for n in row.numbers if n.role == "value")
            ccy = p.currency(row, printed, block, "list")
            out.append(
                Holding(
                    name,
                    value,
                    row.line,
                    "list",
                    (_by_title(row) or (None, None))[1],
                    code=_code(name, [], p.code_column(row, block)),
                    symbol=_symbol(text),
                    currency=ccy,
                )
            )
    # Values that are shares of one same total are in one currency.
    same = {h.currency for h in out if h.line in shares and h.currency}
    for h in out:
        if len(same) == 1 and h.line in shares:
            h.currency = h.currency or next(iter(same))
    if out:  # an overview prints cash too: it counts beside the holdings only
        out += cash
    lines = {h.line for h in out}
    out += [h for h in _deposits(p) if h.line not in lines]
    _name_lines(p, out)
    return sorted(out, key=lambda h: h.line)


def _deposits(p: _Page) -> list[Holding]:
    """The cash at two banks or more, above a "BANK DEPOSITS" row that is their sum."""
    out: list[Holding] = []
    for total in p.rows:
        if not total.numbers or not _DEPOSITS.match(p.lines[total.line].cells[0].text):
            continue
        end = total.numbers[0]
        banks: list[tuple[Row, Number]] = []
        for row in reversed(p.rows[: total.line]):
            n = next((n for n in row.numbers if abs(n.x1 - end.x1) <= SAME_COLUMN and n.amounts), None)
            if n is None:
                break
            banks.insert(0, (row, n))
        if len(banks) > 1 and end.amounts and sum(n.amounts[0] for _, n in banks) == end.amounts[0]:
            out += [
                Holding(
                    p.lines[row.line].cells[0].text.rstrip("# "),
                    n.amounts[0],
                    row.line,
                    "cash",
                    symbol=_symbol(n.text),
                )
                for row, n in banks
            ]
    return out


def _name_lines(p: _Page, out: list[Holding]) -> None:
    """Adds the second half of the names, where most holdings print it on a line of its own below:
    "ALPHABET INC" over "USD0.001 Cls A Common Stock"."""
    held = [h for h in out if h.proof != "cash"]
    below: list[tuple[Holding, str]] = []
    for h in held:
        row, under = p.rows[h.line], p.rows[h.line + 1] if h.line + 1 < len(p.rows) else None
        at = next((w.x0 for w in row.words if h.name.startswith(w.text)), None)
        if under is None or at is None or not under.words or under.top - row.top > TITLE_GAP:
            continue
        right = min((n.x0 for n in row.numbers if n.x0 > at), default=float("inf"))
        text = _joined([w for w in under.words if w.x1 < right])  # "Plus 116 Days" stands under the price
        figures = [w for w in under.words if _is_amount(w)]
        another = any(abs(n.x1 - w.x1) <= SAME_COLUMN for n in row.numbers for w in figures)
        inside = abs(under.words[0].x0 - at) <= OVERLAP and not another
        if inside and re.search(r"[^\W\d_]{2}", text) and not _TOTAL.match(text) and text not in h.name:
            below.append((h, text))
    if len(below) >= ARITHMETIC_ROWS and 3 * len(below) >= 2 * len(held):
        for h, text in below:
            h.name = f"{h.name} {text}"
