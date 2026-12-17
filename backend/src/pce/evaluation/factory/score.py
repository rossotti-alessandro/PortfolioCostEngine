"""Score one pipeline's facts on one unit, and say for every missed figure where it was lost.

Pairing rule (protocol, ``pce.evaluation.metrics``): a fact can stand for a gold figure when it is on the
same page, its label carries at least half of the gold label's words, and a rate is compared only with a
rate. Two ways to pair, both reported:

- **best pairing** (primary): the largest set of one-to-one pairs with equal values (maximum bipartite
  matching). Order does not matter, so a pipeline is not punished for printing extra look-alike rows.
  Values are compared by size: expense tables print fees as debits "(1,105.93)", which is a sign, not a
  different figure.
- **protocol greedy** (``metrics.score``): gold figures in order, each takes the first fitting fact. On price
  lists with many "Minimum" rows an earlier figure can take the fact a later one needed, so it undercounts
  pipelines that output more candidates. It is kept so numbers line up with the scorecard (75.9% on 11 Dec).

The November lab rule ("lenient": magnitudes, value first, any unit) is kept too: it is why 87-90% and
75.9% coexisted.
"""

from __future__ import annotations

from decimal import Decimal

from ...extraction.layout import PageInfo
from ...extraction.models import Fact
from ..metrics import GoldItem, _page_ok, bbox_hit, fact_value, gold_decimal, label_match, score, unit_ok
from .steps import printed_values

# Where a gold figure was lost, in pipeline order.
CAUSES = ("correct", "not_read", "read_not_located", "located_mislabelled", "wrong_value")


def fact_dict(f: Fact) -> dict:
    d = f.model_dump(mode="json")
    d["needs_review"] = bool(f.review and f.review.status == "needs_review")
    return d


def _max_pairs(fits: list[list[int]], n_facts: int) -> dict[int, int]:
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


def _lenient(gold: list[GoldItem], facts: list[dict]) -> int:
    """November lab rule: same magnitude and half the label words, value-equal first, any unit."""
    free = list(range(len(facts)))
    hits = 0
    for g in gold:
        want = gold_decimal(g.value)
        if want is None:
            continue
        for i in free:
            v = facts[i].get("value")
            if v is not None and abs(Decimal(v)) == abs(want) and label_match(g, facts[i]):
                free.remove(i)
                hits += 1
                break
    return hits


def score_unit(gold: list[GoldItem], facts: list[Fact], pages: list[PageInfo]) -> dict:
    dicts = [fact_dict(f) for f in facts]
    values = [fact_value(d.get("value")) for d in dicts]
    wants = [gold_decimal(g.value) if g.value is not None else None for g in gold]
    fits = [
        [i for i, d in enumerate(dicts) if _page_ok(g, d) and unit_ok(g, d) and label_match(g, d)]
        for g in gold
    ]
    # a fee printed "(1,105.93)" in a fund's expense table is a debit sign, not another figure: compare sizes
    exact = [
        [
            i
            for i in fits[k]
            if values[i] is not None and wants[k] is not None and abs(values[i]) == abs(wants[k])
        ]
        for k in range(len(gold))
    ]
    pairs = _max_pairs(exact, len(dicts))
    used = set(pairs.values())
    read = printed_values(pages)
    seen = {abs(v) for v in values if v is not None}
    causes = dict.fromkeys(CAUSES, 0)
    out = {"accepted_correct": 0, "accepted_wrong": 0, "misread": 0, "accepted_misread": 0}
    zero = bbox_checked = bbox_hits = 0
    hits, acc_hits = [], []
    for k, g in enumerate(gold):
        want = wants[k]
        if k in pairs:
            d = dicts[pairs[k]]
            causes["correct"] += 1
            out["accepted_correct"] += not d["needs_review"]
            hits.append("1")
            acc_hits.append("0" if d["needs_review"] else "1")
            hit = bbox_hit(g, d)
            if hit is not None:
                bbox_checked += 1
                bbox_hits += hit
            continue
        hits.append("0")
        acc_hits.append("0")
        wrong = next((i for i in fits[k] if i not in used), None)
        if wrong is not None:  # a fact claims this figure's label with another number
            used.add(wrong)
            d = dicts[wrong]
            causes["wrong_value"] += 1
            out["accepted_wrong"] += not d["needs_review"]
            zero += values[wrong] == 0 and want != 0
            # a misread is a wrong number AT the gold figure's spot (both boxes known: clean copies only);
            # otherwise the figure was missed and a look-alike row was paired with it
            if bbox_hit(g, d):
                out["misread"] += 1
                out["accepted_misread"] += not d["needs_review"]
        elif want is not None and abs(want) in seen:
            causes["located_mislabelled"] += 1
        elif want is not None and abs(want) not in read:
            causes["not_read"] += 1
        else:
            causes["read_not_located"] += 1
    greedy = score(gold, dicts, exhaustive=True)
    return {
        "gold": len(gold),
        "predicted": len(dicts),
        "accepted": sum(1 for d in dicts if not d["needs_review"]),
        "correct": causes["correct"],
        "greedy_correct": greedy.correct,
        "value_found": greedy.value_found,
        "lenient": _lenient(gold, dicts),
        "wrong_value": causes["wrong_value"],
        "missing_as_zero": zero,
        "bbox_checked": bbox_checked,
        "bbox_hits": bbox_hits,
        **out,
        "hits": "".join(hits),  # per gold figure, in gold order: the paired tests compare these
        "acc_hits": "".join(acc_hits),
        **{f"cause_{c}": v for c, v in causes.items()},
    }
