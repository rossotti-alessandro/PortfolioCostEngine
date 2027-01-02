"""Source tiers, conflict rules and a 0-100 confidence score for every cost figure (SC-7.13).

Implements docs/research/COST_PROTOCOL.md section 3. A figure's score starts from its source's tier and is
adjusted by fixed rules; it never changes an amount and never picks between two figures by averaging. Only a
person's confirmation marks a figure verified. Weights are a proposal to calibrate on the gold set (SC-7.26).

The score is analytical metadata: it does not move a figure in or out of the totals.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from .money import D

# Tier -> (base score, plain-language source).
TIERS: dict[str, tuple[int, str]] = {
    "T1": (95, "Charge on the client's own papers"),
    "T2": (85, "Client's contract or individual fee agreement"),
    "T3": (80, "Issuer disclosure for the exact share class"),
    "T4": (75, "Bank aggregate for the client"),
    "T5": (65, "Licensed database by ISIN"),
    "T6": (60, "Bank public price list"),
    "T7": (50, "Reference-data model"),
    "T8": (20, "Analyst assumption"),
}
EMT_BASE = 85  # an EMT row is the issuer's own dated data: one notch above a KID
NAME_ONLY_CAP = 40
CAP = 99
RATE_TOL_BPS = Decimal("2")
REL_TOL = {"rate": Decimal("0.05"), "amount": Decimal("0.02")}
AMOUNT_TOL = Decimal("1")


def band(score: int | None) -> str | None:
    """COST_PROTOCOL bands. Below 40 a figure is a range only, never a headline."""
    if score is None:
        return None
    return (
        "strong"
        if score >= 85
        else "supported"
        if score >= 65
        else "indicative"
        if score >= 40
        else "range_only"
    )


def within_tolerance(a: object, b: object, kind: str = "amount") -> bool:
    """Rates: 2 bps or 5% relative. Amounts: CHF 1 or 2% relative (protocol conflict rule 4)."""
    x, y = D(a), D(b)
    diff = abs(x - y)
    absolute = RATE_TOL_BPS if kind == "rate" else AMOUNT_TOL
    return diff <= absolute or diff <= REL_TOL[kind] * max(abs(x), abs(y))


@dataclass
class Claim:
    """One source's value for one cost. ``tier`` is T1..T8; ``period_end`` and ``as_of`` are ISO dates."""

    source: str
    tier: str
    value: Decimal
    kind: str = "amount"  # amount | rate
    as_of: str | None = None
    name_only_match: bool = False


@dataclass
class Score:
    score: int
    band: str | None
    tier: str
    source: str
    reasons: list[str] = field(default_factory=list)
    verified: bool = False


def score(
    tier: str,
    *,
    base: int | None = None,
    name_only_match: bool = False,
    years_outside_period: int = 0,
    rate_without_base: bool = False,
    corroborated: bool = False,
    conflicted: bool = False,
    extraction_penalty: int = 0,
    confirmed_by_person: bool = False,
) -> Score:
    """Tier base score, then the protocol adjustments in order, capped at 99 (name-only match at 40)."""
    pts, source = TIERS[tier]
    pts = base if base is not None else pts
    reasons = [f"{source}: {pts}"]

    def adj(delta: int, why: str) -> None:
        nonlocal pts
        pts += delta
        reasons.append(f"{why}: {delta:+d}")

    if years_outside_period:
        adj(-10 * years_outside_period, "Document dated outside the cost period")
    if rate_without_base:
        adj(-15, "Rate without a stated base")
    if corroborated:
        adj(10, "Matched by another source")
    if conflicted:
        adj(-20, "Another source disagrees")
    if extraction_penalty:
        adj(-abs(extraction_penalty), "Low reading confidence")
    pts = max(0, min(pts, CAP))
    if name_only_match and pts > NAME_ONLY_CAP:
        reasons.append(f"Matched by name only, not by ISIN: capped at {NAME_ONLY_CAP}")
        pts = NAME_ONLY_CAP
    if confirmed_by_person:
        reasons.append("Confirmed by a person")
    return Score(pts, band(pts), tier, source, reasons, confirmed_by_person)


@dataclass
class Resolution:
    """Winner by the conflict rules, the cross-checks kept beside it, or no winner and a review."""

    winner: Claim | None
    cross_checks: list[Claim]
    conflicts: list[tuple[Claim, Claim]]
    review: str | None = None


def _rank(c: Claim) -> tuple[int, str]:
    # Lower tier number wins (specific beats general, observed beats computed); newer as-of breaks ties.
    return (int(c.tier[1:]), "" if c.as_of is None else _invert(c.as_of))


def _invert(iso: str) -> str:
    return "".join(chr(255 - ord(ch)) for ch in iso)  # sorts newest first


def resolve(claims: list[Claim]) -> Resolution:
    """Apply the conflict rules to candidate values for one cost. Never averages."""
    if not claims:
        return Resolution(None, [], [])
    ordered = sorted(claims, key=_rank)
    top = ordered[0]
    same = [c for c in ordered[1:] if c.tier == top.tier and c.as_of == top.as_of]
    clash = [c for c in same if not within_tolerance(c.value, top.value, top.kind)]
    if clash:
        return Resolution(
            None,
            [],
            [(top, c) for c in clash],
            review="Two sources of the same standing disagree: a person picks, the values are not averaged.",
        )
    rest = ordered[1:]
    conflicts = [(top, c) for c in rest if not within_tolerance(c.value, top.value, top.kind)]
    return Resolution(top, rest, conflicts)


# ------------------------------------------------------------------ figures of one analysis

_FIXED_TIER = {
    "observed": "T1",
    "contractual": "T2",
    "public_tariff": "T6",
    "illustrative": "T8",
    "maximum": "T8",
}
_ISSUER_DOCS = {"kid", "termsheet", "emt"}
_BANK_DOCS = {"cost_report", "portfolio_statement", "cash_statement"}
CONFIRMED = {"accepted", "corrected", "manual"}


def tier_of(measurement: str, doc_types: set[str]) -> tuple[str, int | None] | None:
    """Tier (and a base-score override) of a figure from its measurement and the documents behind it."""
    if measurement in _FIXED_TIER:
        return _FIXED_TIER[measurement], None
    if measurement != "estimated":
        return None  # unknown and not applicable have no figure to score
    if "emt" in doc_types:
        return "T3", EMT_BASE
    if doc_types & _ISSUER_DOCS:
        return "T3", None
    if doc_types & _BANK_DOCS:
        return "T4", None
    if "tariff" in doc_types:
        return "T6", None
    return "T7", None


def score_atoms(atoms: list[dict], facts: dict[int, dict], doc_types: dict[int, str]) -> dict[str, dict]:
    """Confidence of every figure in a ledger payload (``atom_dict`` rows), keyed by atom id.

    facts: id -> {document_id, status}; doc_types: document id -> doc_type. A figure corroborated by another
    source within tolerance gains, one contradicted loses and is flagged; both keep their own amount.
    """
    by_id = {a["id"]: a for a in atoms}
    partners: dict[str, list[str]] = {}
    for a in atoms:
        if a.get("corroborates") in by_id:
            partners.setdefault(a["id"], []).append(a["corroborates"])
            partners.setdefault(a["corroborates"], []).append(a["id"])
    out: dict[str, dict] = {}
    for a in atoms:
        ev = [facts[i] for i in a.get("evidence_fact_ids", []) if i in facts]
        t = tier_of(a["measurement"], {doc_types.get(f["document_id"], "") for f in ev})
        if t is None or a.get("amount") is None:
            continue
        agree = disagree = False
        for pid in partners.get(a["id"], []):
            other = by_id[pid].get("amount")
            if other is None:
                continue
            if within_tolerance(a["amount"], other):
                agree = True
            else:
                disagree = True
        s = score(
            t[0],
            base=t[1],
            rate_without_base=a.get("rate_bps") is not None and a.get("basis_amount") is None,
            corroborated=agree and not disagree,
            conflicted=disagree,
            confirmed_by_person=bool(ev) and all(f.get("status") in CONFIRMED for f in ev),
        )
        out[a["id"]] = {
            "score": s.score,
            "band": s.band,
            "tier": s.tier,
            "source": s.source,
            "reasons": s.reasons,
            "verified": s.verified,
            "conflict": disagree,
        }
    return out
