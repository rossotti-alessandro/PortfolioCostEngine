"""Holdings proposed for a person to check (SC-5.98): rows whose own figures prove nothing.

``holdings`` and ``columns`` count a row only when the page proves it, so a table that prints no price, no
code and no total of its own gave nothing at all. Here two small learned models judge each row that stands
under the guessed columns: the first says from its name alone whether it names a product ("Azimut Trend A")
or something else ("Money in", "Total equities"), the second adds the table around it, its titles and its
figures. A likely row becomes a fact that waits for a person and is in no total until then (``analysis``).

A third model judges the page as a whole by its words (SC-5.101): trades, donations, budgets and balances by
fund print rows that prove themselves too. What was read on a page that hardly prints a client's list
waits for a person.

The models are one scikit-learn pickle, ``data/rows.pkl``, trained by ``pce.evaluation.train_rows`` on public
pages and loaded only when its SHA-256 is the pinned one. ``PCE_ROW_MODEL=off`` disables them.
"""

from __future__ import annotations

import math
import os
import re
import threading
from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import replace
from functools import cache
from pathlib import Path
from statistics import median

import numpy as np

from . import columnmodel, columns
from . import holdings as h
from .layout import PageInfo

MODEL = Path(__file__).parent / "data" / "rows.pkl"
MODEL_SHA256 = "a1725c5ef443c4d4f58ff78aa31b1f8a6a6cbdba2a8dd69ae066904d2d6ed625"
PROOF = "proposed"
REASON = "columns_proposed"  # why such a holding waits for a person
LIKELY = 0.5  # shown from this probability on
SEEN = 0.5  # a table that names mostly products read elsewhere shows them again: gains, trades, top ten
DOUBTFUL = 0.05  # a row read as a holding waits for a person below this probability (SC-5.99)
NO_LIST = 0.3  # a page below this probability hardly prints a list of holdings (SC-5.101)
MIN_LETTERS = 80
_LOCK = threading.Lock()
_MODEL: dict | None = None

_INSTRUMENT = re.compile(
    r"\b(?:fund|etf|inc|corp|ltd|plc|sa|spa|ag|se|nv|trust|shares|cl|class|ucits|bond|note|treas|fondo|btp|"
    r"gmbh|sicav|co|group|holdings?|reit|adr)\b",
    re.I,
)
_TERMS = re.compile(r"\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d%|20[2-9]\d")  # a coupon or a maturity
_FIGURE = re.compile(r"\d[\d.,]*")
_DAY = re.compile(r"\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}")
_SHARE = re.compile("%")
_ABOUT_HOLDINGS = re.compile(
    r"holding|portfolio|position|portafogl|titoli|bestand|wertpapier|depot|investment", re.I
)
_ABOUT_OTHERS = re.compile(
    r"summary|allocation|sector|performance|income|cash flow|riepilogo|composizione|overview|ripartizione|"
    r"settor",
    re.I,
)


# "Acquisti", "Rimborsi" as a row of its own: what follows was bought and sold in the year
_MOVED = re.compile(
    r"^(?:acquisti|vendite|rimborsi|(?:aumenti|incrementi|diminuzioni|decrementi)(?: per .*)?|purchases|"
    r"sales|redemptions|additions|disposals|käufe|zugänge|verkäufe|abgänge|achats|ventes|remboursements)\W*$",
    re.I,
)


def available() -> bool:
    return os.environ.get("PCE_ROW_MODEL", "on").lower() != "off" and (bool(_MODEL) or MODEL.is_file())


def _model() -> dict:
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            from .linker import load

            _MODEL = load(MODEL, MODEL_SHA256)
        return _MODEL


@cache
def _letters():
    from sklearn.feature_extraction.text import HashingVectorizer

    return HashingVectorizer(analyzer="char_wb", ngram_range=(2, 4), n_features=2**15, alternate_sign=False)


@cache
def _page_words():
    from sklearn.feature_extraction.text import HashingVectorizer

    return HashingVectorizer(
        token_pattern=r"[^\W\d_]{2,}",  # noqa: S106 (words, not a password)
        ngram_range=(1, 2),
        n_features=2**16,
        alternate_sign=False,
        binary=True,
    )


def page_features(page: PageInfo):
    """The words and pairs of words of a page, and how much of it is rows of figures, dates and shares."""
    from scipy.sparse import csr_matrix, hstack

    texts = [ln.text for ln in page.lines if ln.text.strip()]
    n = len(texts) + 1
    figures = [len(_FIGURE.findall(t)) for t in texts]
    counts = [sum(f > 1 for f in figures), sum(f > 3 for f in figures)]
    counts += [sum(len(x.findall(t)) for t in texts) for x in (_DAY, _SHARE)]
    shape = [0.3 * min(1.0, c / n) for c in counts]
    return hstack([_page_words().transform(["\n".join(texts)]), csr_matrix([shape])]).tocsr()


def holds_list(page: PageInfo) -> bool:
    """Whether a page may print what a client holds; a page with hardly any words is not judged."""
    if not available() or sum(len(ln.text) for ln in page.lines) < MIN_LETTERS:
        return True
    return bool(_model()["pages"].predict_proba(page_features(page))[0, 1] >= NO_LIST)


def name_features(names: Sequence[str]):
    """Groups of two to four letters; every digit counts as the same one."""
    return _letters().transform([" ".join(re.sub(r"\d", "0", n).split())[:80] for n in names])


def read_table(page: PageInfo) -> tuple[PageInfo, list[int], list[columns.Column], list[h.Holding]]:
    """The table of a page under its guessed columns: the page as read, the printed line of each of its
    lines, the columns and the rows."""
    one, origin = columns.side_by_side(page) or (page, list(range(len(page.lines))))
    guessed = columns.guess_columns(one)
    if not any(c.role == "value" for c in guessed):
        guessed = columns._names_and_amounts(one) or guessed
    kinds = h.kind_lines(one)
    return one, origin, guessed, [r for r in columns.read_rows(one, guessed) if r.line not in kinds]


def features(
    page: PageInfo, guessed: Sequence[columns.Column], rows: Sequence[h.Holding], named: np.ndarray
) -> np.ndarray:
    """One line of features per row; ``named``: the probability that its name is one of a product."""
    n = len(rows)
    values = [float(r.value) for r in rows]
    largest = max(map(abs, values))
    printed = Counter(
        x for ln in page.lines for c in ln.cells if (x := columnmodel._figure(c.text.strip(), page.mark))
    )
    title = next(c.title for c in guessed if c.role == "value")
    words = f"{columnmodel._titles_above(page, page.lines[rows[0].line].bbox[1])} " + " ".join(
        c.title for c in guessed
    )
    head = " ".join(ln.text for ln in page.lines[: max(3, rows[0].line)])[:600]
    roles = {c.role for c in guessed}
    names = Counter(r.name for r in rows)
    own = [
        [
            bool(r.isin or columns._CODE.fullmatch(r.code or "")),
            bool(_TERMS.search(r.name)),
            bool(_INSTRUMENT.search(r.name)),
            len(r.name),
            v < 0,
            v == int(v),
        ]
        for r, v in zip(rows, values, strict=True)
    ]
    table = [
        float(named.mean()),
        float(np.median(named)),
        float((named > 0.5).mean()),
        float(named.min()),
        n,
        math.log10(median(map(abs, values)) + 1),
        *np.mean(np.array(own, float), axis=0),
        len(set(values)) / n,
        len(names) / n,
        len(guessed),
        "quantity" in roles,
        "price" in roles,
        "code" in roles,
        any(abs(sum(values) - a) <= abs(a) / 1e4 + 0.01 for a in printed),
        h._role(title) == "value",
        bool(columnmodel._MARKET.search(title)),
        bool(columnmodel._MARKET.search(words)),
        bool(h._MOVEMENTS.search(words)),
        bool(h._MOVEMENTS.search(head)),
        bool(columnmodel._NOT_HELD.search(head)),
        bool(columnmodel._PAID.search(head)),
        n / max(1, sum(bool(re.search(r"\d", ln.text)) for ln in page.lines)),
        bool(_ABOUT_HOLDINGS.search(head)),
        bool(_ABOUT_OTHERS.search(head)),
    ]
    return np.array(
        [
            [
                *table,
                named[i],
                *own[i],
                names[r.name],
                math.log10(abs(values[i]) + 1),
                i / n,
                bool(r.currency),
                printed[values[i]],
                abs(values[i]) / largest,
            ]
            for i, r in enumerate(rows)
        ],
        float,
    )


def chances(page: PageInfo, guessed: Sequence[columns.Column], rows: Sequence[h.Holding]) -> np.ndarray:
    """The probability of each row to be a holding."""
    model = _model()
    named = model["names"].predict_proba(name_features([r.name for r in rows]))[:, 1]
    return model["rows"].predict_proba(features(page, guessed, rows, named))[:, 1]


def _short(name: str) -> str:
    return re.sub(r"\W+", "", name.casefold())[:18]


def likely(page: PageInfo, elsewhere: Collection[str]) -> list[h.Holding]:
    """The rows of a page that are probably holdings. ``elsewhere``: names read on the other pages."""
    if not available():
        return []
    one, origin, guessed, rows = read_table(page)
    moved = next((i for i, r in enumerate(rows) if _MOVED.match(r.name)), len(rows))
    if not rows:
        return []
    known = {_short(n) for n in elsewhere}
    if sum(_short(r.name) in known for r in rows) >= SEEN * len(rows):
        return []
    return [
        replace(r, line=origin[r.line], proof=PROOF)
        for i, (r, p) in enumerate(zip(rows, chances(one, guessed, rows), strict=True))
        if p >= LIKELY
        and i < moved
        and not columns.NOT_A_HOLDING.match(r.name)
        and not columns.OWED.match(r.name)
    ]


def doubtful(page: PageInfo) -> dict[int, h.Holding]:
    """Printed line -> row, for the rows of a page that are almost surely no holdings."""
    if not available():
        return {}
    one, origin, guessed, rows = read_table(page)
    if not rows:
        return {}
    return {origin[r.line]: r for r, p in zip(rows, chances(one, guessed, rows), strict=True) if p < DOUBTFUL}
