"""Fact-level matching and scores. The one matching rule every strategy is scored with.

A predicted fact matches a gold item when, on the same document (and page when both give one):
- the gold item names a fact key and the fact has that key, or
- both carry a fee code and the codes are equal, or
- at least half of the gold label's words (lowercase, accents stripped, >= 3 letters) appear in the
  fact's label + evidence snippet.
A match with an equal value (Decimal after normalisation, no tolerance) is ``correct``; a match with a
different value is ``wrong_value``, the dangerous error: a confident, wrong number. A gold value of
``None`` means "must stay unknown": a predicted number there, zero included, is ``wrong_value`` and also
counts as ``missing_as_zero`` when it is 0. Matching is one-to-one: value-equal pairs by maximum
matching (as many gold figures as possible get a fact with their value, whatever their order; a fee
printed as a debit "(1,105.93)" is compared by size), then each figure still open takes the first
remaining fact that fits its label, which makes it ``wrong_value`` (SC-17.15). ``pairing="greedy"`` keeps
the rule used until 2026-12-12: figures in order, each takes the value-equal candidate or else the first.
"""

from __future__ import annotations

import functools
import re
import unicodedata
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel

# A number as printed: 1.78 % / 1,78% / 1'250.00 / 1.250,50 / 1\u202f250,00 / 900’000. A plain space is
# not a thousands separator here: table cells are space-separated ("4'500 200.00").
_NUM = re.compile(r"-?\d{1,3}(?:[.,'’\u00a0\u202f]\d{3}(?!\d))+(?:[.,]\d+)?|-?\d+(?:[.,]\d+)?")
# Rates printed in per mille or basis points, as signs or words.
_SMALL_RATE = re.compile(
    r"\d\s*(?:(?P<mille>‰|(?:per|pro|pour)?\s*mille\b|promille\b)|bps?\b|basis\s?points?\b|punt[oi] base\b)",
    re.I,
)
_WORD = re.compile(r"[a-z]{3,}")


def numbers(text: str | None) -> list[Decimal]:
    """Every number printed in ``text`` as Decimal (no floats anywhere)."""
    out = []
    text = text or ""
    for m in _NUM.finditer(text):
        s = re.sub(r"['’\u00a0\u202f]", "", m.group())
        rate = text[m.end() : m.end() + 2].lstrip().startswith(("%", "‰"))
        head, sep, tail = s.lstrip("-").rpartition("," if "," in s else ".")
        if "," in s and "." in s:  # the last separator is the decimal one
            dec = "," if s.rfind(",") > s.rfind(".") else "."
            s = s.replace("." if dec == "," else ",", "").replace(",", ".")
        elif sep and s.count(sep) == 1 and (len(tail) != 3 or rate or head in ("0", "")):
            s = s.replace(",", ".")  # 1,08 / 0,500 % / 0.125: one separator is a decimal point
        elif sep:  # 1.250 / 1,250 / 1.250.000: thousands
            s = s.replace(",", "").replace(".", "")
        try:
            out.append(Decimal(s))
        except InvalidOperation:
            continue
    return out


def to_decimal(value: str | None) -> Decimal | None:
    """The first number of a value string ('1,08 %' -> 1.08, 'Up to €300' -> 300), or None."""
    ns = numbers(value)
    return ns[0] if ns else None


def gold_decimal(value: str | None) -> Decimal | None:
    """A gold value is one figure, so a space between digit groups is a thousands mark ("2 850" -> 2850).
    A rate is compared in percent, as the app states it: "0,45 ‰" is 0.045, "10 bps" is 0.1."""
    if not value:
        return to_decimal(value)
    value = value.replace("\u2018", "\u2019")  # a left quote used as thousands mark ("5\u2018000")
    number = to_decimal(re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", value))
    if number is None or not (m := _SMALL_RATE.search(value)):
        return number
    return number / (10 if m.group("mille") else 100)


def fact_value(value: str | None) -> Decimal | None:
    """A fact's value is already canonical ("1250.00", "0.500"); printed forms fall back to ``to_decimal``."""
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except InvalidOperation:
        return to_decimal(str(value))


def same_value(a: Decimal | None, b: Decimal | None) -> bool:
    return (a is None and b is None) or (a is not None and b is not None and a == b)


def max_pairs(fits: list[list[int]], n_facts: int) -> dict[int, int]:
    """Maximum bipartite matching (Kuhn): gold index -> fact index, as many pairs as possible."""
    owner: list[int | None] = [None] * n_facts

    def take(g: int, seen: set[int]) -> bool:
        for i in fits[g]:
            if i in seen:
                continue
            seen.add(i)
            if owner[i] is None or take(owner[i], seen):
                owner[i] = g
                return True
        return False

    for g in range(len(fits)):
        take(g, set())
    return {g: i for i, g in enumerate(owner) if g is not None}


def words(text: str | None) -> set[str]:
    return set(_words(text or ""))


@functools.lru_cache(maxsize=200_000)
def _words(text: str) -> frozenset[str]:
    """Cached: the factory compares the same labels millions of times (SC-17.23)."""
    t = unicodedata.normalize("NFKD", text.lower())
    return frozenset(_WORD.findall("".join(c for c in t if not unicodedata.combining(c))))


class GoldItem(BaseModel):
    """One labelled value. ``value=None`` means the truth is "not determined" and must stay unknown."""

    file: str
    value: str | None
    key: str | None = None
    label: str = ""
    fee_code: str | None = None
    page: int | None = None
    bbox: list[float] | None = None  # the value's box, PDF points, top-left origin


def label_match(gold: GoldItem, fact: dict) -> bool:
    if gold.key:
        return fact.get("key") == gold.key
    if gold.fee_code and fact.get("fee_code"):
        return gold.fee_code == fact["fee_code"]
    want = words(gold.label)
    have = words(f"{fact.get('label', '')} {(fact.get('evidence') or {}).get('snippet', '')}")
    return bool(want) and len(want & have) * 2 >= len(want)


def unit_ok(gold: GoldItem, fact: dict) -> bool:
    """A rate is only compared with a rate, an amount with an amount (a KID prints both on one row)."""
    if gold.key or gold.value is None:
        return True
    gold_rate = "%" in gold.value or bool(_SMALL_RATE.search(gold.value))
    field = fact.get("field") or ""
    return gold_rate == (
        "pct" in field or field == "rate_alternative"
    )  # a price list's other rates (SC-17.17)


def _page_ok(gold: GoldItem, fact: dict) -> bool:
    page = (fact.get("evidence") or {}).get("page")
    return gold.page is None or page is None or gold.page == page


def bbox_hit(gold: GoldItem, fact: dict) -> bool | None:
    """Does the fact's box contain the centre of the gold value box? None when either has no box."""
    fb = (fact.get("evidence") or {}).get("bbox")
    if not gold.bbox or not fb:
        return None
    cx, cy = (gold.bbox[0] + gold.bbox[2]) / 2, (gold.bbox[1] + gold.bbox[3]) / 2
    return fb[0] - 1 <= cx <= fb[2] + 1 and fb[1] - 1 <= cy <= fb[3] + 1


@dataclass
class Outcome:
    gold: GoldItem
    fact: dict | None
    status: str  # correct | wrong_value | missed
    missing_as_zero: bool = False


@dataclass
class Scores:
    gold: int = 0
    predicted: int = 0  # facts in scope for precision (None when the gold list is not exhaustive)
    correct: int = 0
    wrong_value: int = 0
    missing_as_zero: int = 0
    missed: int = 0
    gold_valued: int = 0  # gold items with a number (not "must stay unknown")
    value_found: int = 0  # of those, values present somewhere among the predicted facts, label ignored
    bbox_checked: int = 0
    bbox_hits: int = 0
    exhaustive: bool = True
    outcomes: list[Outcome] = field(default_factory=list)

    def add(self, other: Scores) -> None:
        for k in (
            "gold",
            "gold_valued",
            "predicted",
            "correct",
            "wrong_value",
            "missing_as_zero",
            "missed",
            "value_found",
            "bbox_checked",
            "bbox_hits",
        ):
            setattr(self, k, getattr(self, k) + getattr(other, k))
        self.exhaustive = self.exhaustive and other.exhaustive
        self.outcomes += other.outcomes

    @property
    def recall(self) -> float | None:
        return self.correct / self.gold if self.gold else None

    @property
    def precision(self) -> float | None:
        return self.correct / self.predicted if self.exhaustive and self.predicted else None

    @property
    def f1(self) -> float | None:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if p and r else None

    @property
    def wrong_value_rate(self) -> float | None:
        """Share of matched predictions that carry a wrong number: the error the product cannot afford."""
        n = self.correct + self.wrong_value
        return self.wrong_value / n if n else None

    @property
    def value_recall(self) -> float | None:
        return self.value_found / self.gold_valued if self.gold_valued else None

    @property
    def bbox_hit_rate(self) -> float | None:
        return self.bbox_hits / self.bbox_checked if self.bbox_checked else None

    def summary(self) -> dict:
        r = lambda x: None if x is None else round(x, 4)  # noqa: E731
        return {
            "gold": self.gold,
            "predicted": self.predicted if self.exhaustive else None,
            "correct": self.correct,
            "wrong_value": self.wrong_value,
            "missing_as_zero": self.missing_as_zero,
            "missed": self.missed,
            "precision": r(self.precision),
            "recall": r(self.recall),
            "f1": r(self.f1),
            "wrong_value_rate": r(self.wrong_value_rate),
            "value_recall": r(self.value_recall),
            "bbox_hit_rate": r(self.bbox_hit_rate),
        }


def score(gold: list[GoldItem], facts: list[dict], exhaustive: bool = True, pairing: str = "best") -> Scores:
    """Score one document's predicted ``facts`` (fact dicts as the pipeline emits them) against ``gold``.

    ``exhaustive``: the gold list holds every value of the kinds in scope, so unmatched predictions are
    false positives and precision is defined. Partial lists (a few values a human read) give recall only.
    """
    s = Scores(gold=len(gold), predicted=len(facts), exhaustive=exhaustive)
    values = [fact_value(f.get("value")) for f in facts]
    wants = [gold_decimal(g.value) if g.value is not None else None for g in gold]
    fits = [
        [i for i, f in enumerate(facts) if _page_ok(g, f) and unit_ok(g, f) and label_match(g, f)]
        for g in gold
    ]
    if pairing == "greedy":
        pairs: dict[int, int] = {}
    else:
        size = lambda v: None if v is None else abs(v)  # noqa: E731
        exact = [
            [i for i in fits[k] if same_value(size(values[i]), size(wants[k]))] for k in range(len(gold))
        ]
        pairs = max_pairs(exact, len(facts))
    used = set(pairs.values())
    for k, g in enumerate(gold):
        want = wants[k]
        s.gold_valued += want is not None
        if want is not None and any(v == want and _page_ok(g, f) for v, f in zip(values, facts, strict=True)):
            s.value_found += 1
        if k in pairs:
            best = pairs[k]
        else:
            cands = [i for i in fits[k] if i not in used]
            if not cands:
                s.missed += 1
                s.outcomes.append(Outcome(g, None, "missed"))
                continue
            # greedy: value-equal candidate first; otherwise the first in reading order (what an analyst sees)
            best = next((i for i in cands if same_value(values[i], want)), cands[0])
        used.add(best)
        fact, got = facts[best], values[best]
        if k in pairs or same_value(got, want):
            s.correct += 1
            s.outcomes.append(Outcome(g, fact, "correct"))
            hit = bbox_hit(g, fact)
            if hit is not None:
                s.bbox_checked += 1
                s.bbox_hits += hit
        else:
            zero = got == 0 and (want is None or want != 0)
            s.wrong_value += 1
            s.missing_as_zero += zero
            s.outcomes.append(Outcome(g, fact, "wrong_value", zero))
    return s
