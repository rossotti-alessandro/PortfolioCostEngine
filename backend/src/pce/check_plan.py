"""What a person still has to accept before the result can be used, by area (SC-8.40).

Pure function over the analysis payload: it never changes an amount. Only the figures behind the counted cost
lines and the positions are considered; a value read but used nowhere needs nobody. Each line is

- ``confirmed``: a person accepted, corrected or typed every value it rests on;
- ``check``: something says a person should look, and ``reasons`` says what;
- ``passed``: read by the machine, every automatic check fine, nothing left to ask.

The firm's review policy (SC-11.17) decides how much is asked beyond the reader's own doubts: ``light`` only
the doubts, ``balanced`` also any line worth 5% of the known cost, ``strict`` every unconfirmed line.

``p_right`` (0 to 1, in a value's review) is the measured probability that the figure is right. It comes from
the accuracy model, not from here. Until every machine-read figure has one, ``accuracy`` stays None: a guess
is never shown as a measurement. For one document the score can be off by about ten points, so ``accuracy``
is given in steps of five, rounded down. It says nothing about a fee that was not read at all.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from decimal import ROUND_DOWN, Decimal

from .finance.claims import CONFIRMED
from .finance.money import D
from .review_points import LOW_CONFIDENCE, UNREVIEWED_SHARE

OCR_ENGINES = ("ocr", "tesseract", "paddle", "doctr", "rapid")  # same list as frontend lib/trail.ts
# Set with the accuracy model (SC-17.24): of the figures scoring 0.9 or more, 97% were right on 485 public
# price-list pages. Billed fees and fund costs were not in that test and carry no score. On simulated scans
# 94%, photos untested: a scanned figure is always asked and never scored.
MIN_P_RIGHT = Decimal("0.9")
POSITIONS = "positions"


def _scanned(ref: Mapping) -> bool:
    return any(k in (ref.get("engine") or "").lower() for k in OCR_ENGINES)


def _doubts(ref: Mapping) -> list[str]:
    """Why this one value needs a person, from what the reader recorded about it."""
    if ref["status"] in CONFIRMED:
        return []
    out = []
    review = ref.get("review") or {}
    if review.get("status") == "needs_review":
        out.append("flagged")
    if _scanned(ref):
        out.append("scanned")
    if ref.get("confidence") is not None and D(str(ref["confidence"])) < LOW_CONFIDENCE:
        out.append("low_confidence")
    p = review.get("p_right")
    if p is not None and D(str(p)) < MIN_P_RIGHT:
        out.append("low_score")
    return out


def _probability(refs: list[Mapping]) -> Decimal | None:
    """Probability that every value behind a line is right; None if one has no reliable score."""
    p = Decimal(1)
    for r in refs:
        if r["status"] in CONFIRMED:
            continue
        measured = (r.get("review") or {}).get("p_right")
        if measured is None or _scanned(r):
            return None
        p *= D(str(measured))
    return p


def _line(
    key: str, area: str, label: str, amount: Decimal | None, refs: list[Mapping], reasons: list[str]
) -> dict:
    confirmed = bool(refs) and all(r["status"] in CONFIRMED for r in refs)
    return {
        "key": key,
        "area": area,
        "label": label,
        "amount": None if amount is None else str(amount),
        "state": "confirmed" if confirmed else "check" if reasons else "passed",
        "reasons": [] if confirmed else reasons,
        "fact_ids": [r["fact_id"] for r in refs if r["status"] not in CONFIRMED],
        "evidence": refs,
    }


def _pct(part: Decimal, whole: Decimal) -> int | None:
    """Whole percent, rounded down: 99.6% covered must not read as 100."""
    return int((part / whole * 100).quantize(Decimal(1), rounding=ROUND_DOWN)) if whole > 0 else None


def check_plan(
    result: Mapping,
    position_refs: Mapping[int, Mapping],
    policy: str = "balanced",
    review_above: Decimal | None = None,
) -> dict:
    """``position_refs``: evidence of each holding's value, by fact id. The rest is read from ``result``."""
    ledger = result["current"]
    total = D(ledger["total_known"])
    lines: list[dict] = []
    probabilities: list[tuple[Decimal, Decimal | None]] = []
    missing: dict[str, int] = {}
    for a in ledger["atoms"]:
        if a.get("role") == "unknown":
            missing[a["layer"]] = missing.get(a["layer"], 0) + 1
        if a.get("role") != "counted":
            continue
        amount = D(a["amount"])
        # the holding value a rate applies to is checked once, under positions
        refs = [
            e for e in a.get("evidence") or [] if e["role"] != "basis" and e["fact_id"] not in position_refs
        ]
        reasons = list(dict.fromkeys(r for e in refs for r in _doubts(e)))
        if (a.get("confidence") or {}).get("conflict"):
            reasons.append("sources_disagree")
        if not refs:
            reasons.append("no_source")
        if policy != "light" and total and amount / total >= UNREVIEWED_SHARE:
            reasons.append("large_share")
        elif policy == "strict":
            reasons.append("policy")
        if review_above is not None and amount >= review_above:
            reasons.append("above_amount")
        lines.append(_line(a["id"], a["layer"], a["label"], amount, refs, reasons))
        # the amount differs from the printed one: the person who checks it must be told why
        if m := re.search(r"annualised × 365/(\d+)", a.get("formula") or ""):
            lines[-1]["scaled_days"] = int(m[1])
        probabilities.append((amount, _probability(refs) if refs else None))
    for h in result["holdings"]:
        ref = position_refs.get(h["fact_id"])
        refs = [ref] if ref else []
        value = None if h.get("value") in (None, "") else D(h["value"])
        if value is None:
            missing[POSITIONS] = missing.get(POSITIONS, 0) + 1
        reasons = [r for e in refs for r in _doubts(e)] or (["policy"] if policy == "strict" else [])
        lines.append(_line(f"position:{h['fact_id']}", POSITIONS, h["name"], value, refs, reasons))

    keys = list(
        dict.fromkeys([POSITIONS, *sorted({x["area"] for x in lines} | set(missing), key=_layer_order)])
    )
    areas = []
    for key in keys:
        own = [x for x in lines if x["area"] == key]
        if not own and not missing.get(key):
            continue
        areas.append(
            {
                "key": key,
                "amount": str(sum((D(x["amount"]) for x in own if x["amount"] is not None), Decimal(0))),
                "figures": len(own),
                "to_check": sum(1 for x in own if x["state"] == "check"),
                "not_determined": missing.get(key, 0),
            }
        )
    costs = [x for x in lines if x["area"] != POSITIONS]
    covered = sum((D(x["amount"]) for x in costs if x["state"] != "check"), Decimal(0))
    to_check = [x for x in lines if x["state"] == "check"]
    # costs before positions, then the largest amount: the first row is the one that moves the total most
    to_check.sort(key=lambda x: (x["area"] == POSITIONS, -D(x["amount"] or 0)))
    machine = any(x["state"] != "confirmed" for x in costs)  # all accepted by people: nothing to estimate
    measured = machine and all(p is not None for _, p in probabilities)
    accuracy = _pct(sum((amount * (p or 0) for amount, p in probabilities), Decimal(0)), total)
    return {
        "figures": len(lines),
        "confirmed": sum(1 for x in lines if x["state"] == "confirmed"),
        "passed": sum(1 for x in lines if x["state"] == "passed"),
        "covered_pct": _pct(covered, total),
        "accuracy": accuracy // 5 * 5 if measured and accuracy is not None else None,
        "areas": areas,
        "to_check": to_check,
    }


def _layer_order(key: str) -> int:
    return -1 if key == POSITIONS else int(key[1:])
