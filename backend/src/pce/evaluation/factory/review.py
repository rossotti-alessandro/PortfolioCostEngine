"""Multi-agent review: readers propose, a learned scorer ranks, a local language model judges the rest.

Agents, in order: six readers propose figures (stored outputs); the learned fusion model (fusion.py) keeps
the best label of each cluster; where it is unsure, one call per page asks the local model to pick the right
label from the readers' candidates, or none. The retrieval variant (RAG) also shows the judge the most similar
labelled figures of the training set, so it sees how such rows were labelled elsewhere.

The judge never writes a number: it only chooses among labels that readers pinned to a printed value. Its
answers go to a person unless the judge and the scorer agree. Loopback server only.
"""

from __future__ import annotations

import hashlib
import json
import re
import urllib.request

from ...extraction.models import Fact
from . import corpus, fusion, local_vlm

CACHE = corpus.ROOT / "var" / "factory" / "review"
MAX_ITEMS = 40  # one prompt per page; the least sure clusters first

PROMPT = """You check fee figures read from one page of a bank or insurance document.
For each numbered item you get the number, the text around it and candidate labels proposed by
different readers. Answer with the letter of the label that correctly names what the number is a fee
for, or N if the number is not a fee or no label is right. One line per item, like "3: b". Nothing else.
"""


def _examples(unit: corpus.Unit, snippets: list[str], k: int = 8) -> str:
    """The training set's gold figures whose labels share most words with this page's rows."""
    bank = _bank()
    want = set().union(*(fusion._words(s) for s in snippets)) if snippets else set()
    best = sorted(bank, key=lambda e: -len(want & e[0]))[:k]
    return "\n".join(f"- {label} | {value}" for _, label, value in best if want)


_BANK: list | None = None


def _bank() -> list:
    global _BANK
    if _BANK is None:
        data = json.loads((corpus.ROOT / "data" / "gold" / "fresh" / "h4" / "fees.json").read_text())
        _BANK = [
            (fusion._words(it["label"]), it["label"], it["value"])
            for p in data["pages"].values()
            for it in p["items"]
        ]
    return _BANK


def _ask(url: str, text: str) -> str:
    body = {"messages": [{"role": "user", "content": text}], "temperature": 0, "max_tokens": 400}
    req = urllib.request.Request(  # noqa: S310 - http to a loopback host, checked by check_url
        f"{local_vlm.check_url(url)}/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    with opener.open(req, timeout=3600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def judged(unit: corpus.Unit, got: dict[str, list[Fact]], url: str, rag: bool) -> list[Fact]:
    from .methods import _copy, _same

    b = fusion.bundle()
    out: list[Fact] = []
    unsure = []
    for c in fusion.clusters(got, _same):
        p = b["model"].predict_proba([fusion.features(unit, got, c, i) for i in range(len(c))])[:, 1]
        best = max(range(len(c)), key=lambda i, p=p: p[i])
        if p[best] >= b["accept"]:
            out.append(_copy(c[best][1], "accepted"))
            continue
        labels: list[int] = []  # one candidate per distinct label, best first
        for i in sorted(range(len(c)), key=lambda i, p=p: -p[i]):
            if all(fusion._words(c[i][1].label) != fusion._words(c[j][1].label) for j in labels):
                labels.append(i)
        unsure.append((p[best], c, labels[:4], best))
    unsure.sort(key=lambda t: -t[0])
    ask, rest = unsure[:MAX_ITEMS], unsure[MAX_ITEMS:]
    for pb, c, _, best in rest:  # too many for one prompt: the scorer's choice, for review
        if pb >= fusion.INCLUDE:
            out.append(_copy(c[best][1], "needs_review", "not_judged"))
    if not ask:
        return out
    lines, snippets = [], []
    for k, (_, c, labels, _) in enumerate(ask, 1):
        f = c[labels[0]][1]
        snip = (f.evidence.snippet if f.evidence else "")[:160]
        snippets.append(snip)
        opts = "  ".join(f"{'abcd'[j]}) {c[i][1].label}" for j, i in enumerate(labels))
        lines.append(f"{k}. number {f.value} | text: {snip} | {opts}")
    text = PROMPT + (
        "\nLabelled examples from other documents:\n" + _examples(unit, snippets) + "\n" if rag else ""
    )
    text += "\nItems:\n" + "\n".join(lines)
    key = hashlib.sha256(text.encode()).hexdigest()[:16]
    path = CACHE / f"{unit.page_id}-{key}.txt"
    if path.exists():
        answer = path.read_text()
    else:
        answer = _ask(url, text)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(answer)
    picks = {int(m[1]): m[2].lower() for m in re.finditer(r"(\d+)\s*[:.)]\s*([a-dA-DnN])", answer)}
    for k, (pb, c, labels, best) in enumerate(ask, 1):
        pick = picks.get(k)
        if pick and pick != "n" and "abcd".index(pick) < len(labels):
            i = labels["abcd".index(pick)]
            sure = i == best and pb >= 0.5  # judge and scorer agree
            out.append(_copy(c[i][1], "accepted" if sure else "needs_review", None if sure else "judge"))
        elif pb >= fusion.INCLUDE:  # judge says no fee or did not answer: kept for a person, never dropped
            out.append(_copy(c[best][1], "needs_review", "judge_no"))
    return out
