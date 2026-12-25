"""A local search index of a document's printed lines, each with its page and box (SC-16.5).

Lexical BM25 over short windows (the line and its neighbours, so a row finds its table heading), with a
crude prefix stem so "commissioni" meets "commissione" and "custody" meets "custodia". A line and a question
that name the same fee type in any language ("custody fee", "Diritti di custodia", "Depotgebühr") share a
fee-code term from the app's own label vocabulary (``vocab.map_fee_label``). Everything stays in
this process: no embedding service, no external call. Indexes live in memory per document file hash and
are rebuilt after a restart; an erased document's index is gone with the process or the next eviction.
"""

from __future__ import annotations

import math
import re
import threading
import unicodedata
from collections import Counter, OrderedDict
from dataclasses import dataclass
from pathlib import Path

from ..extraction import layout
from ..extraction.numbers import find_numbers
from ..extraction.vocab import FEE_LABELS, map_fee_label, ocr_clean

FIGURE_BOOST = (
    1.5  # a line that prints a rate or an amount is what a cost question is after; a heading is not
)
STEM = 6  # characters kept per word: enough to separate fee words, short enough to join EN/IT/DE/FR forms
WINDOW = 1  # neighbouring lines on each side that add context to a line
CACHE_DOCS = 64
TITLE_LINES, TITLE_CHARS = 14, 240
STOP = set(
    """the a an of to in on for and or is are was be by with what which how much many does do at from
    this that il lo la le gli di da del della dei delle per con che cosa quale quali quanto quanti come
    sono una un der die das des den dem ein eine und oder ist sind wie viel welche was mit von zu im am
    fur les du de une et ou est sont quel quelle quels combien comment pour avec sur dans au aux""".split()
)


@dataclass(frozen=True)
class Passage:
    document_id: int
    filename: str
    page: int
    bbox: tuple[float, float, float, float]
    text: str
    context: str  # the line with its neighbours, what the search scores
    title: str = ""  # what the document is: its lines rarely repeat the product's or the bank's name


def terms(text: str) -> list[str]:
    """Lower-case, accent-free word stems; numbers are kept whole."""
    plain = unicodedata.normalize("NFKD", text.lower()).encode("ascii", "ignore").decode()
    out = []
    for w in re.findall(r"[a-z]+|\d+(?:[.,]\d+)*", plain):
        if w in STOP or (w.isalpha() and len(w) < 2):
            continue
        out.append(w if w[0].isdigit() else w[:STEM])
    return out


def fee_code(text: str) -> list[str]:
    """The fee type a text names, as one search term ("#custody"), or nothing."""
    code = map_fee_label(text)
    return [f"#{code.lower()}"] if code else []


# words every fee line shares: a match on these alone says nothing about which fee was asked for
GENERIC = set(
    terms("fee fees cost costs charge charges commission commissione costi spese gebühr kosten frais")
)
# what else "What is the custody fee?" says in four languages without narrowing the question
ASKING = GENERIC | set(terms("qual hoch hohe diritti droits tariffa tariffe annual annuale charged rate"))


def prints_figure(text: str) -> bool:
    """A rate, a currency amount or a number with decimals: what a fee line prints, unlike an id or a year."""
    return any(n.is_rate or n.currency or re.search(r"[.,]\d\d?$", n.text) for n in find_numbers(text))


def fee_lines(question: str, items: list[Passage]) -> list[Passage]:
    """The lines printing the fee type the question names, when it names nothing else ("Depotgebühr?").

    The app's vocabulary answers that alone: the same lines in every language, at once, no model asked. One
    line of each document comes first, the one that starts with the fee's name before a minimum or a note.
    """
    code = map_fee_label(question)
    patterns = [pat for c, pat in FEE_LABELS if c == code]
    if not code or any(set(terms(pat.sub(" ", question))) - ASKING for pat in patterns):
        return []
    found = [
        (min(m.start() for pat in patterns if (m := pat.search(ocr_clean(p.text)))), n, p)
        for n, p in enumerate(items)
        if prints_figure(p.text) and map_fee_label(p.text) == code
    ]
    seen: Counter[int] = Counter()
    ranked = []
    for at, n, p in sorted(found, key=lambda x: x[:2]):
        ranked.append((seen[p.document_id], at, n, p))
        seen[p.document_id] += 1
    return [p for *_, p in sorted(ranked, key=lambda x: x[:3])]


def query_terms(question: str) -> list[str]:
    return list(dict.fromkeys(terms(question) + fee_code(question)))


def title(filename: str, first_lines: list[str]) -> str:
    """The file name and the short lines at the top of page one."""
    top = " ".join(x for x in first_lines[:TITLE_LINES] if len(x) < 80)
    return f"{Path(filename).stem} {top}"[:TITLE_CHARS]


def passages(document_id: int, filename: str, pages: list[layout.PageInfo]) -> list[Passage]:
    out = []
    head = title(filename, [ln.text for pg in pages[:1] for ln in pg.lines if ln.text.strip()])
    for pg in pages:
        lines = [ln for ln in pg.lines if ln.text.strip()]
        for i, ln in enumerate(lines):
            ctx = " ".join(x.text for x in lines[max(0, i - WINDOW) : i + WINDOW + 1])
            out.append(Passage(document_id, filename, ln.page, tuple(ln.bbox), ln.text, ctx, head))
    return out


class Index:
    """BM25 over passages (k1 1.2, b 0.75); the line itself counts twice, its neighbours and title once."""

    def __init__(self, items: list[Passage]) -> None:
        self.items = items
        # a fee-type term only on lines that print a figure: a heading ("multi-custodian client") names no fee
        self.tf = [
            Counter(
                (terms(p.text) + (fee_code(p.text) if prints_figure(p.text) else [])) * 2
                + terms(f"{p.title} {p.context}")
            )
            for p in items
        ]
        self.len = [sum(t.values()) for t in self.tf]
        self.boost = [FIGURE_BOOST if prints_figure(p.text) else 1.0 for p in items]
        self.avg = (sum(self.len) / len(self.len)) if self.len else 1.0
        df: Counter[str] = Counter()
        for t in self.tf:
            df.update(t.keys())
        n = len(items)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def ranked(self, question: str) -> list[tuple[int, float]]:
        """Every passage that shares a term with the question, as (position, score), best first."""
        q = query_terms(question)
        scored = []
        for i, tf in enumerate(self.tf):
            s = 0.0
            for w in q:
                f = tf.get(w, 0)
                if f:
                    s += self.idf[w] * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * self.len[i] / self.avg))
            if s > 0:
                scored.append((i, s * self.boost[i]))
        return sorted(scored, key=lambda x: -x[1])

    def search(self, question: str, k: int = 5) -> list[tuple[float, set[str], Passage]]:
        """Best passages as (score, question terms matched, passage); neighbours of a better hit
        on the same page are skipped, so five hits are five places, not one table row five times."""
        q = query_terms(question)
        scored = [(s, {w for w in q if w in self.tf[i]}, i) for i, s in self.ranked(question)]
        out: list[tuple[float, set[str], Passage]] = []
        taken: set[tuple[int, int, int]] = set()
        for s, matched, i in scored:
            p = self.items[i]
            if (p.document_id, p.page, i) in taken:
                continue
            out.append((s, matched, p))
            taken.update((p.document_id, p.page, j) for j in range(i - 2 * WINDOW, i + 2 * WINDOW + 1))
            if len(out) == k:
                break
        return out


_CACHE: OrderedDict[str, list[Passage]] = OrderedDict()
_LOCK = threading.Lock()


def document_passages(document_id: int, filename: str, sha256: str, path: str) -> list[Passage]:
    """A stored PDF's passages, read once and kept for the most recent documents."""
    key = f"{document_id}:{sha256}"
    with _LOCK:
        if key in _CACHE:
            _CACHE.move_to_end(key)
            return _CACHE[key]
    return remember(document_id, filename, sha256, layout.read_pdf(Path(path)))


def remember(document_id: int, filename: str, sha256: str, pages: list[layout.PageInfo]) -> list[Passage]:
    """Keep the passages of a document just read, so the first question does not read (or OCR) it again."""
    items = passages(document_id, filename, pages)
    with _LOCK:
        _CACHE[f"{document_id}:{sha256}"] = items
        while len(_CACHE) > CACHE_DOCS:
            _CACHE.popitem(last=False)
    return items


def forget(document_id: int) -> None:
    """Drop a document's index (erasure, re-read)."""
    with _LOCK:
        for key in [k for k in _CACHE if k.startswith(f"{document_id}:")]:
            del _CACHE[key]
