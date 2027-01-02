"""Which column of a holdings table is which, learned from labelled pages (SC-5.86).

Every bank titles its columns in its own words, or not at all, so lists of known titles do not carry over to
a bank the app has never seen. A forest of decision trees judges each column by what stands in it (figures,
codes, dates, words), by where it stands, by its title and by the arithmetic between the columns: the value
is often the product of two others. ``guess`` then picks the best set of columns together.

A guess proves nothing. ``columns.learned_rows`` shows only rows whose own figures add up under the guessed
columns; for the others a person confirms the guess on the Documents page.

The model is a scikit-learn pickle in ``data/columns.pkl``, trained by ``pce.evaluation.train_columns`` on
public pages and loaded only when its SHA-256 is the pinned one. ``PCE_COLUMN_MODEL=off`` disables it.
"""

from __future__ import annotations

import math
import os
import re
import threading
from collections.abc import Sequence
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING

import numpy as np

from . import holdings as h
from .layout import PageInfo

if TYPE_CHECKING:
    from .columns import Column

MODEL = Path(__file__).parent / "data" / "columns.pkl"
MODEL_SHA256 = "366f06c5ac9d4cc350fb6032a9b261c5ced5e6282806bbdef477c379149b9fe0"
SURE = 0.2  # below this probability of a value column, the table is not taken for one of holdings
ARITHMETIC = 2.5  # weight of columns that multiply out, beside the probabilities
CANDIDATES = 5  # columns tried for each role
_LOCK = threading.Lock()
_MODEL = None

_KINDS = (
    h._QUANTITY,
    h._PRICE,
    h._VALUE,
    h._OTHER,
    h._CODE_TITLE,
    h._NAMES,
    h._FACE,
    *(
        re.compile(words, re.I)
        for words in (
            r"cost|basis|einstand|kauf|achat|carico|acquisto|revient|book|buch",
            r"gain|loss|gewinn|verlust|unreal|utile|perdit|plus|moins|change|änder|\+/-|p&l|p/l|return|perf",
            r"%|percent|weight|alloc|peso|poids|anteil|gewicht|assets|of (?:port|net|total)",
            r"yield|income|interest|zins|rendit|dividend|coupon|accru|marchzins|ratei",
            r"date|datum|data\b|matur|fällig|échéance|scadenza",
            r"market|current|aktuell|closing|total|actuel|attual|kurswert|amount|betrag|montant|importo",
            r"prior|previous|opening|beginning|begin|vorjahr|précédent|preced|last",
            r"sector|class|type|currency|währung|devise|divisa|country|rating|ticker|isin",
        )
    ),
)
_PAID = re.compile(
    r"divid|paid|payment|received|purchas|sale|sold|proceeds|verkauf|ricevut|versement|ausschütt", re.I
)
# A table under one of these titles lists what was sold, paid or earned, not what is held.
_NOT_HELD = re.compile(
    r"\b(?:sold|sales?|proceeds|received|dividends? per|per share amount|verkauft|verkaufs?(?:kurs|preis)|"
    r"ricevut|versement|ausschüttung|activity|debit|credit|deposits?|withdraw)",
    re.I,
)
_MARKET = re.compile(r"\bmarket\b|mercato|march[ée]|marktwert|kurswert|mercado|fair value", re.I)
_CHANGE = re.compile(r"price|prezzo|cours|%|variazion|percent|gain|change|differen", re.I)
_CELLS = tuple(
    re.compile(p)
    for p in (
        r"%",
        r"[$£€]|CHF|EUR|USD|GBP",
        r"^[A-Z]{2}[A-Z0-9]{9}\d$",
        r"^[A-Z][A-Z0-9.]{0,5}$",
        r"^[A-Z]{3}$",
        r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}-\d\d",
        r"^[-–(+]|\)$|-$",
        r"[^\W\d_]{3}",
        r"^\D*\d[\d\s.,’']*$",
        r"[.,]\d\d\D*$",
        r"[.,]\d{4,}\D*$",
        r"^\D*\d+\D*$",
    )
)
FIGURED = 1  # the feature "share of cells that are figures"
WORDS = 2 + 7  # the feature "share of cells with a word in them", see _CELLS
DISTINCT = 2 + 12 + 1  # the feature "share of cells that differ"
_TITLED = {"quantity": 1, "price": 2, "value": 3, "code": 4, "other": 5}

Figures = list[list[float | None]]


def available() -> bool:
    return os.environ.get("PCE_COLUMN_MODEL", "on").lower() != "off" and (bool(_MODEL) or MODEL.is_file())


def _model():
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            from .linker import load

            _MODEL = load(MODEL, MODEL_SHA256)
        return _MODEL


def _figure(text: str, mark: str | None) -> float | None:
    """A cell as a float: only to compare columns, never shown or added up."""
    if not re.search(r"\d", text) or not h._NUMBER.match(text) or h._DATE_ONLY.match(text):
        return None
    amounts = h.readings(text, mark)
    return float(amounts[0]) if amounts else None


def _equal(a: float, b: float) -> bool:
    return abs(a - b) <= max(abs(b) * 0.002, 0.011)


def _products(rows: Figures, n: int) -> dict[tuple[int, int, int], float]:
    """(value, a, b) -> share of the rows where column a times column b gives the value, whole or per 100."""
    out: dict[tuple[int, int, int], float] = {}
    for v in range(n):
        for a in range(n):
            for b in range(a + 1, n):
                if v in (a, b):
                    continue
                full = [
                    (x, y, z)
                    for r in rows
                    if (x := r[a]) and (y := r[b]) and (z := r[v]) and 1 not in (abs(x), abs(y))
                ]
                fits = sum(_equal(x * y, z) or _equal(x * y / 100, z) for x, y, z in full)
                if fits >= 2:
                    out[v, a, b] = fits / len(full)
    return out


def _shares(rows: Figures, v: int, n: int) -> float:
    """The best share of rows where another column prints the value as a percentage of one same total."""
    best = 0.0
    for j in range(n):
        pairs = [(a, b) for r in rows if j != v and (a := r[v]) and (b := r[j]) and 0 < b <= 100]
        totals = [a / b for a, b in pairs if b >= 0.5]
        if len(pairs) >= 4 and len(totals) >= 3 and (total := median(totals)):
            best = max(best, sum(abs(a / total - b) <= 0.06 for a, b in pairs) / len(pairs))
    return best


def _titles_above(page: PageInfo, top: float) -> str:
    above = [b for b in h._titles(page.lines) if b.top <= top + 2]
    return " ".join(w.text for b in above[-1:] for w in b.words)


def _ages(titles: Sequence[str]) -> list[int]:
    """1 for a column of the latest year its table prints in a title, -1 for an earlier one, 0 without."""
    years = [max(map(int, re.findall(r"\b(?:19|20)\d\d\b", t)), default=0) for t in titles]
    last = max(years, default=0)
    return [(1 if y == last else -1) if y else 0 for y in years]


def features(
    page: PageInfo, cols: Sequence[Column], lines: Sequence[int], cells: Sequence[Sequence[str]]
) -> tuple[np.ndarray, dict[tuple[int, int, int], float], str]:
    """One row of features per column, the products found between columns, and the titles of the table.
    ``lines``: the page lines that are its rows; ``cells``: their texts by column."""
    mark = h._decimal_mark([h._row(i, ln) for i, ln in enumerate(page.lines)]) or page.mark
    n, height = len(cols), len(cells)
    total = [bool(h._TOTAL.match(page.lines[i].text)) for i in lines]
    figures = [[_figure(t.strip(), mark) for t in r] for r in cells]
    rows = [r for r, t in zip(figures, total, strict=True) if not t]
    products = _products(rows, n)
    shares = [_shares(rows, v, n) for v in range(n)]
    gives = [max((f for (v, _, _), f in products.items() if v == j), default=0.0) for j in range(n)]
    feeds = [max((f for (_, a, b), f in products.items() if j in (a, b)), default=0.0) for j in range(n)]
    held = [[x for r in rows if (x := r[j]) is not None] for j in range(n)]
    size = [median(map(abs, x)) if x else 0.0 for x in held]
    order = sorted(range(n), key=lambda j: -size[j])
    printed = [x for ln in page.lines for c in ln.cells if (x := _figure(c.text.strip(), mark))]
    titled = [h._role(c.title) for c in cols]
    ages = _ages([c.title for c in cols])
    words = f"{_titles_above(page, page.lines[lines[0]].bbox[1])} {' '.join(c.title for c in cols)}"
    table = [
        *(bool(k.search(words)) for k in _KINDS),
        bool(h._MOVEMENTS.search(words)),
        bool(_PAID.search(words)),
        max(gives),
        max(shares),
        sum(total),
    ]
    out = []
    for j, c in enumerate(cols):
        full = [r[j] for r in cells if r[j]]
        count = len(full) or 1
        added = sum(held[j])
        same = [i for i, r in enumerate(titled) if r and r == titled[j]]
        beside = [
            (len(held[i]) / height, gives[i], _TITLED.get(titled[i] or "", 0)) if 0 <= i < n else (-1, -1, -1)
            for i in (j - 1, j + 1)
        ]
        out.append(
            [
                len(full) / height,
                len(held[j]) / count,
                *(sum(bool(p.search(t)) for t in full) / count for p in _CELLS),
                sum(map(len, full)) / count,
                len(set(full)) / count,
                math.log10(size[j] + 1e-3),
                order.index(j) / n,
                j / n,
                n - 1 - j,
                c.x0 / page.width,
                c.x1 / page.width,
                (c.x1 - c.x0) / page.width,
                n,
                height,
                gives[j],
                feeds[j],
                shares[j],
                len(held[j]) > 2
                and abs(added) > 100
                and any(abs(added - a) <= abs(a) / 1e4 for a in printed),
                sum(a < 0 for a in held[j]) / (len(held[j]) or 1),
                *(bool(k.search(c.title)) for k in _KINDS),
                not c.title,
                len(c.title),
                *(titled[j] == r for r in _TITLED),
                titled[j] is None,
                ages[j],
                ages[j] == 1 and ages.count(1) == 1,
                len(same),
                bool(same) and same[-1] == j,
                *beside[0],
                *beside[1],
                *table,
            ]
        )
    return np.array(out, float), products, words


def choose(
    probabilities: np.ndarray, classes: Sequence[str], products: dict[tuple[int, int, int], float]
) -> tuple[dict[str, int], float]:
    """The most likely roles taken together, each given to one column at most, and the probability of the
    value column. Columns that multiply out speak for each other."""
    at = {c: i for i, c in enumerate(classes)}
    logs = np.log(probabilities + 1e-3)
    gain = logs - logs[:, [at["ignore"]]]  # of a role over none
    n = len(probabilities)

    def likely(role: str) -> list[int]:
        return sorted(range(n), key=lambda j: -probabilities[j, at[role]])[:CANDIDATES]

    best: tuple[float, dict[str, int]] = (-math.inf, {})
    for v in likely("value"):
        for q in (None, *likely("quantity")):
            for p in (None, *likely("price")):
                named = {r: j for r, j in (("value", v), ("quantity", q), ("price", p)) if j is not None}
                if len(set(named.values())) < len(named):
                    continue
                score = sum(gain[j, at[r]] for r, j in named.items())
                if q is not None and p is not None:
                    score += ARITHMETIC * products.get((v, min(q, p), max(q, p)), 0.0)
                for role, least in (("name", -1.0), ("code", 0.0)):
                    free = [j for j in range(n) if j not in named.values()]
                    j = max(free, key=lambda j: gain[j, at[role]], default=None)
                    if j is not None and gain[j, at[role]] > least:
                        named[role] = j
                        score += gain[j, at[role]]
                if score > best[0]:
                    best = (float(score), named)
    roles = best[1]
    return roles, float(probabilities[roles["value"], at["value"]]) if roles else 0.0


def _at_market(cols: Sequence[Column], roles: dict[str, int], x: np.ndarray) -> None:
    """Cost, book value and market value stand side by side: the one the titles call market is the value."""
    titles = [c.title for c in cols]
    if _MARKET.search(titles[roles["value"]]):
        return
    ages = _ages(titles)
    others = [
        j
        for j, t in enumerate(titles)
        if j not in roles.values() and _MARKET.search(t) and not _CHANGE.search(t) and x[j, FIGURED] > 0.5
    ]
    if others:
        roles["value"] = max(others, key=lambda j: ages[j])


def guess(
    page: PageInfo, cols: Sequence[Column], lines: Sequence[int], cells: Sequence[Sequence[str]]
) -> dict[int, str] | None:
    """Column index -> role, or None when the table does not look like one of holdings."""
    if len(cols) < 2 or not available():
        return None
    x, products, words = features(page, cols, lines, cells)
    # "Operazione" may be the kind of a holding: a list of movements prints no market value
    valued = any(_MARKET.search(c.title) and not _CHANGE.search(c.title) for c in cols)
    if (h._MOVEMENTS.search(words) and not valued) or _NOT_HELD.search(words):
        return None
    model = _model()
    chances, classes = model.predict_proba(x), list(model.classes_)
    roles, sure = choose(chances, classes, products)
    if sure < SURE:
        return None
    if "name" in roles and x[roles["name"], DISTINCT] <= 0.5:  # the same word on every row: the account
        del roles["name"]
    _at_market(cols, roles, x)
    free = [j for j in range(len(cols)) if j not in roles.values()]
    worded = [j for j in free if x[j, WORDS] > 0.5 and x[j, DISTINCT] > 0.5]
    if "name" not in roles and worded:  # a table of holdings has names: the likeliest column of words
        roles["name"] = max(worded, key=lambda j: chances[j, classes.index("name")])
    return {j: r for r, j in roles.items()}
