"""Client scorecard: cost level, data confidence and saving, condensed from one analysis payload.

Pure function of the payload ``api.compute`` builds. It copies cost and saving figures from the engine and
never recomputes them; it only counts and divides to say how sure we are. Every component names the payload
fields it was computed from, so the UI can show the why. Reads client-safe keys only (never ``internal``).

Data confidence is the plain average of the components that apply. Equal weights are a starting point to
calibrate on the pilot; the bands are the ones of docs/research/COST_PROTOCOL.md section 3.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

HUNDRED = Decimal(100)
HALF = Decimal("0.5")
# Cells of the expected-cost matrix that are evidenced. "partial" counts half, "unknown" zero.
FILLED = {"observed", "contractual", "public_tariff", "estimated"}
STRONG_EVIDENCE = ("observed", "contractual")
BANDS = ((85, "strong"), (65, "supported"), (40, "indicative"), (0, "weak"))


def _pct(part: Decimal, whole: Decimal) -> int | None:
    if whole <= 0:
        return None
    return int((part / whole * HUNDRED).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def band(score: int | None) -> str | None:
    if score is None:
        return None
    return next(name for floor, name in BANDS if score >= floor)


def _component(key: str, score: int | None, detail: dict[str, Any], inputs: list[str]) -> dict:
    return {"key": key, "score": score, "detail": detail, "inputs": inputs}


def _coverage(coverage: list[dict]) -> dict:
    filled = partial = unknown = 0
    for row in coverage:
        for state in row["cells"].values():
            if state in FILLED:
                filled += 1
            elif state == "partial":
                partial += 1
            elif state == "unknown":
                unknown += 1
    expected = filled + partial + unknown  # not_applicable cells are not expected
    score = _pct(filled + HALF * partial, Decimal(expected))
    detail = {"filled": filled, "partial": partial, "unknown": unknown, "expected": expected}
    return _component("coverage", score, detail, ["coverage[].cells"])


def _evidence(current: dict) -> dict:
    by = {k: Decimal(v) for k, v in current["by_measurement"].items()}
    known = Decimal(current["total_known"])
    strong = sum((by.get(k, Decimal(0)) for k in STRONG_EVIDENCE), Decimal(0))
    detail = {"strong": str(strong), "known": str(known)}
    return _component(
        "evidence", _pct(strong, known), detail, ["current.by_measurement", "current.total_known"]
    )


def _checked(review: dict | None) -> dict:
    review = review or {}
    facts = review.get("facts", 0) - review.get("rejected", 0)
    reviewed = review.get("reviewed", 0)
    detail = {"reviewed": reviewed, "facts": facts}
    return _component(
        "checked", _pct(Decimal(reviewed), Decimal(facts)), detail, ["review.reviewed", "review.facts"]
    )


def _valued(holdings: list[dict]) -> dict:
    valued = sum(1 for h in holdings if h.get("value") not in (None, ""))
    detail = {"valued": valued, "holdings": len(holdings)}
    return _component("valued", _pct(Decimal(valued), Decimal(len(holdings))), detail, ["holdings[].value"])


def _cost(a: dict) -> dict:
    cur = a["current"]
    comparable = a["scenarios"]["current_comparable"]
    proposal = a["scenarios"]["same_holdings"]["ledger"]
    return {
        "total_known": cur["total_known"],
        "bps": cur["total_bps"],
        "bound": "exact" if cur["is_complete"] else "at_least",
        "unknown_items": len(cur["unknown"]),
        "comparable_bps": comparable["total_bps"],
        "proposal_bps": proposal["total_bps"],
        "hidden_range": a.get("hidden_range"),
        "inputs": [
            "current.total_known",
            "current.total_bps",
            "current.is_complete",
            "scenarios.current_comparable.total_bps",
            "scenarios.same_holdings.ledger.total_bps",
            "hidden_range",
        ],
    }


def _saving(a: dict) -> dict:
    cmp = a["scenarios"]["same_holdings"]["comparison"]
    inputs = ["scenarios.same_holdings.comparison"]
    if not cmp.get("saving_claimed", True):
        return {"claimed": False, "reasons": cmp["caveats"], "inputs": inputs}
    keys = (
        "annual_saving",
        "annual_saving_bps",
        "bound",
        "migration_one_off",
        "first_year_net",
        "payback_months",
    )
    return {"claimed": True, **{k: cmp[k] for k in keys}, "caveats": cmp["caveats"], "inputs": inputs}


def _actions(a: dict) -> list[dict]:
    """What would raise confidence most, in order: missing documents, then high-severity review points."""
    out = [
        {"kind": "request", "key": r["key"], "title": r["title"]}
        for r in sorted(a.get("requests", []), key=lambda r: r["priority"])
        if r.get("status", "open") == "open"
    ]
    out += [
        {"kind": "review_point", "key": p["key"], "title": p["vars"].get("label") or p["kind"]}
        for p in a.get("review_points", [])
        if p["severity"] == "high"
    ]
    return out


# Review-point severities that keep an analysis from "ready", per firm review policy (SC-11.17).
BLOCKING = {"strict": ("high", "medium"), "balanced": ("high", "medium"), "light": ("high",)}


def _unchecked(atoms: list[dict]) -> list[dict]:
    """Counted lines whose every source value is still as read by the machine (no person confirmed it)."""
    return [
        a
        for a in atoms
        if a.get("role") == "counted"
        and a.get("evidence")
        and all(e.get("status") == "extracted" for e in a["evidence"])
    ]


def verdict(a: dict, policy: str = "balanced", review_above: Decimal | None = None) -> dict:
    """Can the automatic result be used? ``incomplete`` when the cost is only a lower bound or positions are
    missing or unvalued, else ``check`` while a blocking review point is open, else ``ready``.

    The firm's policy decides what blocks: ``balanced`` high and medium review points, ``light`` only high
    ones, ``strict`` also every counted line no person has confirmed. ``review_above`` adds every unconfirmed
    counted line of at least that amount (CHF). Reasons are counts of what the payload already lists; zero
    counts are left out. A not-determined cost is counted once, as an unknown cost, not as a review point.
    """
    holdings = a["holdings"]
    points = [
        p
        for p in a.get("review_points", [])
        if p["severity"] in BLOCKING[policy] and p["kind"] != "not_determined"
    ]
    unchecked = _unchecked(a["current"].get("atoms", []))
    counts = {
        "no_positions": int(not holdings),
        "unvalued_positions": sum(1 for h in holdings if h.get("value") in (None, "")),
        "unknown_costs": 0 if a["current"]["is_complete"] else len(a["current"]["unknown"]),
        "open_requests": sum(1 for r in a.get("requests", []) if r.get("status", "open") == "open"),
        "review_points": len(points),
        "unchecked_figures": len(unchecked) if policy == "strict" else 0,
        "above_amount": 0
        if review_above is None
        else sum(1 for x in unchecked if Decimal(x["amount"]) >= review_above),
    }
    blocking = counts["no_positions"] or counts["unvalued_positions"] or not a["current"]["is_complete"]
    to_check = counts["review_points"] or counts["unchecked_figures"] or counts["above_amount"]
    status = "incomplete" if blocking else "check" if to_check else "ready"
    return {"status": status, "reasons": [{"code": k, "n": n} for k, n in counts.items() if n]}


def scorecard(analysis: dict, policy: str = "balanced", review_above: Decimal | None = None) -> dict:
    """Condense an analysis payload into the client scorecard; the verdict follows the firm's policy."""
    components = [
        _coverage(analysis["coverage"]),
        _evidence(analysis["current"]),
        _checked(analysis.get("review")),
        _valued(analysis["holdings"]),
    ]
    scores = [c["score"] for c in components if c["score"] is not None]
    confidence = (
        int((Decimal(sum(scores)) / len(scores)).quantize(Decimal(1), ROUND_HALF_UP)) if scores else None
    )
    actions = _actions(analysis)
    return {
        "confidence": {"score": confidence, "band": band(confidence), "components": components},
        "cost": _cost(analysis),
        "saving": _saving(analysis),
        "actions": actions[:5],
        "actions_total": len(actions),
        "verdict": verdict(analysis, policy, review_above),
    }
