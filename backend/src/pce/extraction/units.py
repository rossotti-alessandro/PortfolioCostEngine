"""Amounts a statement prints in thousands or millions (SC-5.105).

"Importi in euro migliaia" above a table means that its "24.965" is 24,965,000. The unit is applied to what
was read, at the very end, so that every proof before it compares figures as they are printed. It holds for
the list right under its line, and on the next pages as long as the same list goes on. Charts and summaries
print a unit too, above a list in full amounts: holdings of a size or with cents that no list in thousands
has stay as printed, and so do those whose quantity and price give the printed value.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal
from statistics import median

from . import columns
from . import holdings as h
from .layout import PageInfo
from .models import Fact

_CCY = r"(?:(?:euros?|dollars?|pounds?|franken|francs?|franchi|chf|eur|usd|gbp|us\$|[€$£])\.? ?)"
_THOUSANDS = r"(?:migliaia|thousands?|tausend|tsd\.?|milliers|1[.,'’ ]?000|['’]?000['’]?s?)"
_MILLIONS = r"(?:milioni|millions?|millionen|mio\.?|mln\.?)"
_WHAT = (
    r"(?:(?:tutti )?(?:gli )?(?:importi|valori|dati)|(?:all )?(?:amounts?|figures|values?)|"
    r"(?:alle )?(?:beträge|werte|angaben)|(?:tous les )?(?:montants|valeurs|chiffres))"
)
_LINE = re.compile(
    rf"^\W*(?:{_WHAT}(?: (?:are |sono )?(?:espress[ie]|expressed|stated|shown|exprimés))?\W*)?"
    rf"(?:(?:in|en|di) )?(?:{_CCY}?(?:in |en |di )?(?:(?P<k>{_THOUSANDS})|(?P<m>{_MILLIONS})))"
    rf"(?: (?:di |of |d['’])?{_CCY})?\W*$",
    re.I,
)
# "CHF 1000" is an amount, "Thousands" the axis of a chart
_PLAIN = re.compile(r"^\W*(?:[a-z$€£]{0,3} ?1[.,'’ ]?000|[a-z]+)\W*$", re.I)
_CODES = {"euro": "EUR", "€": "EUR", "£": "GBP", "chf": "CHF", "eur": "EUR", "usd": "USD", "gbp": "GBP"}
NEAR = 8  # lines from the unit to the first row of its list, for the titles
SMALL = 200_000  # the middle holding of a list in thousands is hardly above 200 million


_Unit = tuple[float, int, str | None]  # where it begins, the unit, the currency


def stated(text: str) -> int | None:
    """The unit a whole line states: 1,000 for "Importi in euro migliaia"."""
    m = _LINE.match(text.strip()) if len(text) < 80 else None
    return None if m is None or _PLAIN.match(text) else 1_000 if m.group("k") else 1_000_000


def currency(text: str) -> str | None:
    """The one currency the line of a unit names; a dollar may be another country's."""
    found = {code for word, code in _CODES.items() if re.search(rf"(?<![a-z]){word}", text, re.I)}
    return found.pop() if len(found) == 1 else None


def _of_pages(pages: Sequence[PageInfo], tops: dict[int, list[float]]) -> dict[int, list[_Unit]]:
    """Page -> where each unit begins on it and the unit, with the one a list brings from the page before.
    ``tops``: where the holdings of each page stand."""

    def near(page: PageInfo, top: float) -> bool:
        first = min((t for t in tops.get(page.number, []) if t > top), default=None)
        return first is not None and sum(top < ln.bbox[1] < first for ln in page.lines) <= NEAR

    out: dict[int, list[_Unit]] = {}
    for i, page in enumerate(pages):
        here = [
            (ln.bbox[1], unit, currency(ln.text))
            for ln in page.lines
            if (unit := stated(ln.text)) and near(page, ln.bbox[1])
        ]
        before = out.get(pages[i - 1].number, []) if i else []
        if before and columns.goes_on(page, pages[i - 1]):
            here.insert(0, (float("-inf"), *before[-1][1:]))
        out[page.number] = here
    return out


def _in_full(facts: Sequence[Fact]) -> bool:
    """Whether the amounts of a list are printed in full although a unit stands above them."""
    values = [Decimal(f.value or 0) for f in facts]
    if any(v != v.to_integral_value() for v in values) or median(map(abs, values)) > SMALL:
        return True
    multiplied = [
        Decimal(q) * Decimal(p)
        for f in facts
        if (q := f.extra.get("quantity")) and (p := f.extra.get("price"))
        for v in [abs(Decimal(f.value or 0))]
        if any(h._close(Decimal(q) * Decimal(p) / by, v) for by in (1, 100))
    ]
    return 2 * len(multiplied) > len(facts)


def apply(pages: Sequence[PageInfo], facts: list[Fact]) -> None:
    """Multiplies the holdings and the printed totals under a stated unit, and notes the unit on them."""
    if not any(stated(ln.text) for page in pages for ln in page.lines):
        return
    tops: dict[int, list[float]] = defaultdict(list)
    for f in facts:
        if f.kind == "position" and f.evidence.bbox:
            tops[f.evidence.page or 0].append(f.evidence.bbox[1])
    units = _of_pages(pages, tops)
    under: dict[tuple[int, str | None], list[Fact]] = defaultdict(list)
    for f in facts:
        if f.kind not in ("position", "doc_total") or not f.value or not f.evidence.bbox:
            continue
        opened = [
            (unit, ccy) for top, unit, ccy in units.get(f.evidence.page or 0, []) if top < f.evidence.bbox[1]
        ]
        if opened:
            under[opened[-1]].append(f)
    for (unit, ccy), found in under.items():
        held = [f for f in found if f.kind == "position"]
        if not held or _in_full(held):
            continue
        for f in found:
            f.value = str(Decimal(f.value or 0) * unit)
            f.extra["unit"] = str(unit)
            if ccy and f.review and f.review.reasons == ["currency_unclear"]:
                f.currency, f.review = ccy, None
                f.extra.pop("review", None)
            if slack := f.extra.get("slack"):
                f.extra["slack"] = str(Decimal(slack) * unit)
