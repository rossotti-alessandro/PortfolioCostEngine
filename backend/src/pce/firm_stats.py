"""Firm overview: cost level, data confidence and claimed savings across a firm's analysed clients (SC-8.32).

Reads only the client-list summaries (already tenant-scoped and computed by the engine) and never recomputes
a cost. Peers are the firm's own reviews, not a market benchmark. A review whose cost is not determined stays
out of the cost range rather than entering it as zero; an incomplete review enters as "at least", counted.
"""

from __future__ import annotations

from decimal import Decimal
from statistics import median


def _dec(v: object) -> Decimal | None:
    return None if v in (None, "") else Decimal(str(v))


def _sum_bound(bounds: set[str | None]) -> str | None:
    """Bound of a sum. Exact and "at least" parts add up to "at least"; opposite bounds have no common one."""
    inexact = bounds - {"point"}
    if not inexact:
        return "point"
    return inexact.pop() if inexact in ({"at_least"}, {"at_most"}) else None


def firm_stats(rows: list[dict]) -> dict:
    """rows: the /api/prospects list. Money and bps come back as strings.

    The invented demo clients count only until the first real review is analysed (SC-8.49).
    """
    real = [r for r in rows if not r.get("synthetic")]
    if any(r.get("summary") for r in real):
        rows = real
    done = [r for r in rows if r.get("summary")]
    s = [r["summary"] for r in done]
    # Cost level: a review counts once the engine has a known cost and a bps; zero known on an incomplete
    # review means not determined, so it is left out.
    costed = [
        (x, _dec(x["current_bps"]))
        for x in s
        if _dec(x.get("current_bps")) is not None and (x["complete"] or _dec(x["current_known"]))
    ]
    levels = sorted(b for _, b in costed)
    scores = [x["confidence"] for x in s if x.get("confidence") is not None]
    bands: dict[str, int] = {}
    for x in s:
        if x.get("confidence_band"):
            bands[x["confidence_band"]] = bands.get(x["confidence_band"], 0) + 1
    savings = [(x, _dec(x["saving"])) for x in s if _dec(x.get("saving")) is not None]
    claimed = [(x, v) for x, v in savings if v > 0]
    aum = [_dec(x.get("aum")) for x in s]
    return {
        "reviews": {
            "total": len(rows),
            "awaiting_upload": len(rows) - len(done),
            "waiting_documents": sum(1 for x in s if not x["complete"] and x.get("open_requests")),
            "approved": sum(1 for x in s if x.get("approved")),
            "analysed": len(done),
        },
        "assets": str(sum((a for a in aum if a is not None), Decimal(0)))
        if any(a is not None for a in aum)
        else None,
        "cost_bps": {
            "count": len(levels),
            "at_least": sum(1 for x, _ in costed if not x["complete"]),
            "median": str(median(levels)) if levels else None,
            "low": str(levels[0]) if levels else None,
            "high": str(levels[-1]) if levels else None,
        },
        "confidence": {
            "count": len(scores),
            "average": round(sum(scores) / len(scores)) if scores else None,
            "bands": bands,
        },
        "saving": {
            "count": len(claimed),
            "not_exact": sum(1 for x, _ in claimed if x.get("bound") != "point"),
            "bound": _sum_bound({x.get("bound") for x, _ in claimed}),
            "total": str(sum((v for _, v in claimed), Decimal(0))) if claimed else None,
        },
    }
