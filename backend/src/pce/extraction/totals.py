"""The total a statement prints for everything it holds (SC-5.92).

The sum of the holdings read is compared with it, so a list read in part says so. ``find`` prefers a total
that agrees with the holdings; without one, the total the statement states most clearly."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal

from . import holdings as h
from .layout import Line, PageInfo

_BARE = re.compile(
    r"^(?:grand |overall )?totals?$|^(?:gesamt)?summe$|^gesamt(?:total)?$|^totale(?: generale)?$", re.I
)
_WHOLE = re.compile(
    r"^(?:portfolio totals?|(?:managed )?portfolio\b.*\btotal|total managed portfolio|"
    r"total (?:for |of |from )?(?:all |your |the |this |my )*"
    r"(?:(?:ending|market|account|portfolio|asset|current|net|mv of) ?)*"
    r"(?:portfolio|accounts?|holdings?|assets|investments?|value|valuation|investment detail|assets long)|"
    r"(?:ending|closing) (?:account |market |portfolio )?(?:value|balance)|"
    r"(?:account|portfolio|market|asset) value|value of (?:your|the) (?:portfolio|account|investments)|"
    r"gesamt(?:vermögen|wert|depotwert|guthaben)|(?:depot|vermögens)wert(?: gesamt| total)?|"
    r"total (?:vermögen|depot\w*)|"
    r"vermögen total|total (?:général|du portefeuille|portefeuille|des avoirs|des actifs|de la fortune)|"
    r"(?:valeur|fortune) totale(?: du portefeuille)?|"
    r"totale (?:portafoglio|patrimonio|attività|investimenti|titoli)|"
    r"(?:patrimonio|controvalore|valore) (?:complessivo|totale)(?: del portafoglio)?)$",
    re.I,
)
# "as of 06/30/2020", "on Jun 30, 2024", "(31.12.25)", "in GBP"
_WHEN = re.compile(
    r"\(.*?\)|\[.*?\]|\b(?:as of|as at|for|on|at|per|al|au|vom|am|in|IN)\b\s+"
    r"(?=\d|[A-Z]{3}\b|[A-Z][a-z]{2,8} \d).*$|"
    r"\b(?:CHF|EUR|USD|GBP)\b|[$£€:*]",
)


@dataclass
class Total:
    """A printed total: ``agrees`` when the holdings read add up to it, give or take ``slack`` of rounding."""

    value: Decimal
    line: Line
    page: PageInfo
    agrees: bool
    slack: Decimal


def _label(line: Line) -> tuple[list[str], list[h.Number]]:
    """What a line says before its first figure, whole and in its last cell alone (other text may stand on
    the same line), without dates and currencies, and its figures."""
    row = h._row(0, line)
    figures = [n for n in row.numbers if "%" not in n.text and not h._DATE_ONLY.match(n.text)]
    first = min((n.x0 for n in figures), default=float("inf"))
    text = " ".join(w.text for w in row.words if w.x0 < first)
    beside = next((c.text for c in reversed(row.cells) if c.x1 < first), "")
    return [" ".join(_WHEN.sub(" ", t).split()).strip(" -–:,.") for t in (text, beside)], figures


def find(pages: Sequence[PageInfo], held: Sequence[Decimal]) -> Total | None:
    """The printed total of a statement whose holdings read are ``held``."""
    added = sum(held, Decimal(0))
    marks = h._decimal_mark([h._row(i, ln) for p in pages for i, ln in enumerate(p.lines)])
    seen: dict[Decimal, tuple[set[tuple[int, int]], bool, Line, PageInfo]] = {}
    for page in pages:
        for i, line in enumerate(page.lines):
            labels, figures = _label(line)
            strong = any(map(_WHOLE.match, labels))
            if not figures or not (strong or any(map(_BARE.match, labels))):
                continue
            for n in figures:
                for value in h.readings(n.text, marks)[:1]:
                    slack = (Decimal("0.005") if re.search(r"[.,]\d\d$", n.text) else Decimal("0.5")) * (
                        len(held) + 1
                    )
                    if held and abs(value - added) <= slack and slack <= abs(value) / 1000:
                        return Total(value, line, page, True, slack)
                    at, clear, first, where = seen.get(value, (set(), False, line, page))
                    seen[value] = at | {(page.number, i)}, clear or strong, first, where
    # a bare "Total" may close any table: it counts only when it is printed twice and is no less than what
    # was read
    largest = max(held, default=Decimal(0))
    stated = [
        (min(len(at), 2), value, line, page)
        for value, (at, clear, line, page) in seen.items()
        if value > largest and (clear or (len(at) > 1 and value >= added))
    ]
    if not stated:
        return None
    _, value, line, page = max(stated, key=lambda s: s[:2])
    return Total(value, line, page, False, Decimal("0.01") * (len(held) + 1))
