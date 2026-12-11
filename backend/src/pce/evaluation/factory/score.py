"""Score one pipeline's facts on one unit, and say for every missed figure where it was lost.

Matching is the protocol's (``pce.evaluation.metrics.score``): label first, then value, rates only against
rates. The lab harnesses of November compared magnitudes and matched value first; that "lenient" rule is
kept next to it so old and new numbers can be read side by side (it is why 87-90% and 75.9% coexisted).
"""

from __future__ import annotations

from decimal import Decimal

from ...extraction.layout import PageInfo
from ...extraction.models import Fact
from ..metrics import GoldItem, label_match, score, to_decimal
from .steps import printed_values

# Where a gold figure was lost, in pipeline order.
CAUSES = ("correct", "not_read", "read_not_located", "located_mislabelled", "wrong_value")


def fact_dict(f: Fact) -> dict:
    d = f.model_dump(mode="json")
    d["needs_review"] = bool(f.review and f.review.status == "needs_review")
    return d


def _lenient(gold: list[GoldItem], facts: list[dict]) -> int:
    """November lab rule: same magnitude and half the label words, value-equal first, any unit."""
    free = list(range(len(facts)))
    hits = 0
    for g in gold:
        want = to_decimal(g.value)
        if want is None:
            continue
        for i in free:
            v = facts[i].get("value")
            if (
                v is not None
                and abs(Decimal(v)) == abs(want)
                and label_match(g.model_copy(update={"key": None}), facts[i])
            ):
                free.remove(i)
                hits += 1
                break
    return hits


def score_unit(gold: list[GoldItem], facts: list[Fact], pages: list[PageInfo]) -> dict:
    dicts = [fact_dict(f) for f in facts]
    s = score(gold, dicts, exhaustive=True)
    read = printed_values(pages)
    values = {abs(Decimal(d["value"])) for d in dicts if d.get("value") is not None}
    causes = dict.fromkeys(CAUSES, 0)
    acc_correct = acc_wrong = 0
    for o in s.outcomes:
        want = to_decimal(o.gold.value)
        if o.status == "correct":
            causes["correct"] += 1
            acc_correct += not o.fact["needs_review"]
        elif o.status == "wrong_value":
            causes["wrong_value"] += 1
            acc_wrong += not o.fact["needs_review"]
        elif want is not None and abs(want) in values:
            causes["located_mislabelled"] += 1
        elif want is not None and abs(want) not in read:
            causes["not_read"] += 1
        else:
            causes["read_not_located"] += 1
    accepted = sum(1 for d in dicts if not d["needs_review"])
    hits = "".join("1" if o.status == "correct" else "0" for o in s.outcomes)
    acc_hits = "".join(
        "1" if o.status == "correct" and not o.fact["needs_review"] else "0" for o in s.outcomes
    )
    return {
        "gold": s.gold,
        "predicted": len(dicts),
        "accepted": accepted,
        "correct": s.correct,
        "value_found": s.value_found,
        "lenient": _lenient(gold, dicts),
        "accepted_correct": acc_correct,
        "wrong_value": s.wrong_value,
        "accepted_wrong": acc_wrong,
        "missing_as_zero": s.missing_as_zero,
        "bbox_checked": s.bbox_checked,
        "bbox_hits": s.bbox_hits,
        "hits": hits,  # per gold figure, in gold order: the paired tests compare these
        "acc_hits": acc_hits,
        **{f"cause_{k}": v for k, v in causes.items()},
    }
