"""How likely is each fee figure to be right? (SC-17.24)

Every fee figure the readers report gets ``review.p_right``: the measured probability that a person would
confirm it, so the analyst checks the doubtful ones and skips the rest. It never changes a value, a label or
the review status. ``unread_pages`` covers the other risk, fees nobody read: pages of rates with no figure.

A small gradient-boosted model looks only at how the figure was read (which step found it, which checks
passed), its size and unit, its place among the page's other figures, and a few words beside it (a threshold
"up to", a VAT rate, a return). It never sees the bank's name. It is trained and calibrated on hand-labelled
public pages, split by document (``pce.evaluation.trust``; numbers in docs/research/MODEL_FACTORY.md §10.5).

``PCE_TRUST=off`` disables the step. The model file is a scikit-learn pickle, loaded only when its SHA-256
equals ``MODEL_SHA256``. Without it ``p_right`` stays ``None``: not measured, never "safe".
"""

from __future__ import annotations

import importlib.util
import math
import os
import re
import threading
from pathlib import Path

from . import linker
from .layout import PageInfo
from .models import Fact

MODEL = Path(__file__).parent / "data" / "trust.pkl"
MODEL_SHA256 = "d5eedd58357e6f5c9899dc6b6fd493ff758cd3a0f1bf198f5dd0f41de740b64a"
# Only the kinds the labelled pages hold. fee_observed (billed fees on a client report) and product_cost were
# never in them, so they get no score rather than a wrong one (SC-17.25).
KINDS = ("fee_mention", "fee_rule")
REASONS = (
    "engines_disagree",
    "not_confirmed",
    "linker_only",
    "linkers_disagree",
    "table_model_only",
    "rate_out_of_range",
    "separator_ambiguous",
    "zero_in_text",
    "fee_named_by_column_only",
    "amount_implausible",
    "price_alternative",
    "ocr_low_confidence",
)
CHECKS = (
    ("second_reader_agrees", True),
    ("second_reader_agrees", False),
    ("label_on_row", True),
    ("linkers_agree", True),
    ("components_sum_to_total", True),
)
# Words right before a number that make it a bound or a base, not a price (EN DE FR IT ES PT NL DA SV PL CS)
BOUND = re.compile(
    r"(?:\b(?:up to|from|over|above|below|under|between|of|per|on|bis(?: zu)?|ab|über|unter|von|nächsten?|"
    r"jusqu'à|jusqu’à|dès|de|à partir de|au-delà de|entre|sur|fino a|oltre|da|sino a|su|hasta|desde|más de|"
    r"sobre|até|acima de|tot|vanaf|boven|op|op til|over|fra|till|från|av|do|od|powyżej|nad|z)|[<>≤≥])"
    r"\W{0,3}(?:[A-Z]{3}|[€$£]|kr\.?)?\s*$",
    re.I,
)
TAX = re.compile(
    r"\b(?:vat|mwst|ust|tva|iva|i\.v\.a|i\.s|moms|btw|dph|tax|steuer|impost\w*|imposta|podatek|daň|skat|skatt)\b",
    re.I,
)
RETURN = re.compile(
    r"return|rendite|rendement|rendimento|rentab|avkast|afkast|zwrot|výnos|coupon|cedola|perform|interest|"
    r"\bzins|interess|intérêt|variazione",
    re.I,
)
BASE = re.compile(
    r"invest|notional|anlagebetrag|kurswert|kurs\b|nominal|capital|kapital|controvalore|patrimoni|value|"
    r"valeur|valore|wert\b|stück|quantity|price|prezzo|prix|belegg|placer|inwest|assets",
    re.I,
)
_LOCK = threading.Lock()
_MODEL = None


def available() -> bool:
    return (
        os.environ.get("PCE_TRUST", "on").lower() != "off"
        and importlib.util.find_spec("sklearn") is not None
        and MODEL.is_file()
    )


RATE = re.compile(r"\d\s?[%‰]")
MIN_RATES = 5  # a page printing this many rates, none of them read, is a page the readers could not follow


def unread_pages(pages: list[PageInfo], facts: list[Fact]) -> list[int]:
    """Pages that print rates while no fee figure was read there: the analyst reads these by eye."""
    read = {f.evidence.page for f in facts if f.value is not None and f.evidence}
    return [
        p.number
        for p in pages
        if p.number not in read
        and sum(len(RATE.findall(c.text)) for ln in p.lines for c in ln.cells) >= MIN_RATES
    ]


def _model():
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            _MODEL = linker.load(MODEL, MODEL_SHA256)
        return _MODEL


def _rate(f: Fact) -> bool:
    return "pct" in f.field or f.field == "rate_alternative"


def _size(f: Fact) -> float:
    # a model input, not a sum of money: nothing computed here reaches a total
    return abs(float(f.value or 0))


def _overlap(a: list[float], b: list[float], lo: int, hi: int) -> bool:
    return min(a[hi], b[hi]) > max(a[lo], b[lo])


def features(f: Fact, page: list[Fact]) -> list[float]:
    """One figure described for the model; ``page`` holds the fee figures of its page (itself included)."""
    e, x, r = f.evidence, f.extra, f.review
    v, rate, b = _size(f), _rate(f), e.bbox or [0.0] * 4
    printed, snippet = str(x.get("printed") or ""), e.snippet or ""
    at = snippet.find(printed) if printed else -1
    before = snippet[:at] if at >= 0 else ""
    near = snippet[max(0, at - 30) : at + len(printed) + 20] if at >= 0 else snippet[:60]
    row_label = str(x.get("label_rule") or f.label).split("›")[-1]
    others = [g for g in page if g is not f and g.evidence.bbox]
    row = [g for g in others if _overlap(g.evidence.bbox, b, 1, 3)]
    col = [g for g in others if _overlap(g.evidence.bbox, b, 0, 2)]
    sizes = sorted(_size(g) for g in col if _rate(g) == rate)
    middle = sizes[len(sizes) // 2] if sizes else v
    reasons = r.reasons if r else []
    checks = {(c.name, c.passed) for c in r.checks} if r else set()
    out = [
        rate,
        math.log10(v + 1e-4),
        v == 0,
        v >= 1000 and v % 1000 == 0,
        v >= 100 and v % 100 == 0,
        len(re.findall(r"[1-9]", str(f.value))),
        "." in printed or "," in printed,
        str(f.value).startswith("-"),
        bool(r) and r.status == "accepted",
        r is None,
        *(q in reasons for q in REASONS),
        *(c in checks for c in CHECKS),
        *(x.get("fee_context") == q for q in ("label", "heading", "header", "column")),
        *(x.get("label_source") == q for q in ("row", "near", "header", "linker", "table_model")),
        e.region == "table",
        e.region == "text",
        bool(f.fee_code),
        f.kind == "fee_mention",
        e.confidence,
        bool(f.currency),
        bool(re.search(r"[%‰]", printed)),
        bool(re.search(r"[€$£]|[A-Z]{3}|kr|zł|Kč", printed)),
        bool(x.get("row_unit")),
        len(row),
        sum(_rate(g) == rate for g in row),
        len(col),
        len(others),
        sum(map(_rate, row)) / (len(row) or 1),
        sum(map(_rate, others)) / (len(others) or 1),
        math.log10((v + 1e-4) / (middle + 1e-4)),
        sum(g.evidence.bbox[0] > b[0] for g in row),
        sum(g.value == f.value for g in others),
        b[0] / (e.page_width or 600),
        b[1] / (e.page_height or 800),
        (b[2] - b[0]) / (e.page_width or 600),
        len(f.label),
        f.label.count("›"),
        f.label.count("|"),
        len(snippet),
        len(re.findall(r"\d+[.,\d]*", snippet)),
        bool(BOUND.search(before)),
        *(bool(p.search(near)) for p in (TAX, RETURN, BASE)),
        *(bool(p.search(row_label)) for p in (TAX, RETURN, BASE)),
        bool(TAX.search(f.label)),
    ]
    return [float(q) for q in out]


def apply(facts: list[Fact]) -> float | None:
    """Set ``review.p_right`` on every reviewed fee figure, in place; returns their mean (None: no figure)."""
    pages: dict[int | None, list[Fact]] = {}
    for f in facts:
        if f.kind in KINDS and f.value is not None:
            pages.setdefault(f.evidence.page, []).append(f)
    todo = [(f, page) for page in pages.values() for f in page if f.review is not None]
    if not todo:
        return None
    import numpy as np

    m = _model()
    raw = m["trees"].predict_proba(np.array([features(f, page) for f, page in todo]))[:, 1]
    raw = np.clip(raw, 1e-4, 1 - 1e-4)
    p = 1 / (1 + np.exp(-(m["a"] * np.log(raw / (1 - raw)) + m["b"])))
    for (f, _), q in zip(todo, p, strict=True):
        f.review.p_right = round(float(q), 3)
        f.extra["review"] = f.review.model_dump()  # the copy the app stores and shows
    return round(float(p.mean()), 3)
