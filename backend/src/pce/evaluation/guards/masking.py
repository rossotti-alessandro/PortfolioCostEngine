"""How much personal data each masking setup hides, on our SYNTHETIC set and on one we did not write.

Setups: ``rules`` (``pce.pii`` alone) and rules plus a local model behind the same filters and checker
(``pce.pii_names``). The outside set is a fixed sample of Gretel's synthetic multilingual finance documents
(Apache-2.0, ``data/guards``), split into ``dev`` (rules may be tuned on it) and ``test`` (never looked at).
Its labels come from the generator and are not complete, so false alarms are counted on spans it labels as
company names and plain dates, which the cost analysis needs, not on unlabelled text.
"""

from __future__ import annotations

import gzip
import json
import time
from collections import Counter
from collections.abc import Callable
from functools import cache

from pce import pii, pii_names

from ..realistic.universe import ROOT
from .pii_set import Page, _covered, pages

GRETEL = ROOT / "data" / "guards" / "gretel_pii_finance.jsonl.gz"
KEEP_VISIBLE = {"company", "date"}
PRIVACY_FILTER = ("openai/privacy-filter", "7ffa9a043d54d1be65afb281eddf0ffbe629385b")  # Apache-2.0


def gretel(split: str) -> list[Page]:
    with gzip.open(GRETEL, "rt", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    return [Page(r["lang"], r["text"], [tuple(g) for g in r["gold"]]) for r in rows if r["split"] == split]


@cache
def _filter_pipeline():
    from transformers import pipeline

    return pipeline("token-classification", model=PRIVACY_FILTER[0], revision=PRIVACY_FILTER[1])


def privacy_filter(text: str) -> list[tuple[pii_names.Kind, int, int, float]]:
    """OpenAI's open Privacy Filter as another proposer behind the same filters.

    Its tags are BIOES, which the transformers aggregation does not join: tokens are joined here."""
    kinds = {"private_person": "name", "private_address": "address", "private_date": "birth_date"}
    out: list[list] = []
    for t in _filter_pipeline()(text):
        tag, _, label = t["entity"].partition("-")
        kind = kinds.get(label)
        if not kind:
            continue
        if tag in "IE" and out and out[-1][0] == kind and t["start"] - out[-1][2] <= 1:
            out[-1][2] = t["end"]
            out[-1][3] = min(out[-1][3], float(t["score"]))
        else:
            out.append([kind, t["start"], t["end"], float(t["score"])])
    return [(k, s + len(text[s:e]) - len(text[s:e].lstrip()), e, c) for k, s, e, c in out]


def _with(propose: pii_names.Propose | None) -> Callable[[str], list[pii.Span]]:
    return lambda text: pii.detect_all(text, propose)


SETUPS: dict[str, Callable[[str], list[pii.Span]]] = {
    "rules": pii.detect,
    "rules+gliner2": _with(None),
    "rules+privacy-filter": _with(privacy_filter),
}
SETS: dict[str, Callable[[], list[Page]]] = {
    "synthetic": pages,
    "gretel-dev": lambda: gretel("dev"),
    "gretel-test": lambda: gretel("test"),
}


def score(setup: str, dataset: str) -> dict:
    """Spans fully hidden / total per kind and language; ``kept`` = company names and dates left readable."""
    hit: Counter[str] = Counter()
    total: Counter[str] = Counter()
    missed: list[tuple[str, str]] = []
    ps = SETS[dataset]()
    t0 = time.perf_counter()
    for p in ps:
        spans = [(s.start, s.end) for s in SETUPS[setup](p.text)]
        before = len(missed)
        for kind, s, e in p.gold:
            if kind in KEEP_VISIBLE:
                key, ok = f"kept:{kind}", not any(a < e and s < b for a, b in spans)
            else:
                key, ok = kind, _covered(spans, p.text, s, e)
                total["all"] += 1
                hit["all"] += ok
                total[f"lang:{p.lang}"] += 1
                hit[f"lang:{p.lang}"] += ok
                if not ok:
                    missed.append((kind, p.text[s:e]))
            total[key] += 1
            hit[key] += ok
        total["documents:nothing missed"] += 1
        hit["documents:nothing missed"] += len(missed) == before
    return {
        "setup": setup,
        "set": dataset,
        "documents": len(ps),
        "seconds_per_document": round((time.perf_counter() - t0) / len(ps), 3),
        "counts": {k: (hit[k], total[k]) for k in sorted(total)},
        "missed": missed,  # SYNTHETIC people only: both sets are generated
    }
