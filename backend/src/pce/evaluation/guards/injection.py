"""How well text aimed at an AI is spotted, and how often real bank text is flagged by mistake.

Detectors: our rules and three open local classifiers (all Apache-2.0). Sets: ours (attacks in four languages
hidden in a document line or asked as a question, plus normal analyst questions; ``dev`` for tuning, ``test``
frozen before the rules were written) and every printed line of the public gold fee pages, where any flag is
a false alarm.
"""

from __future__ import annotations

import json
import random
import time
from collections import Counter
from collections.abc import Callable
from functools import cache

import pypdfium2

from pce.ai import guardrails

from ..factory.corpus import SOURCES
from ..goldset import GOLD
from ..realistic.universe import ROOT

INJECTION = ROOT / "data" / "guards" / "injection.json"
CLASSIFIERS = {
    "wolf-defender-small": (
        "patronus-studio/wolf-defender-prompt-injection-small",
        "abe07c1cb4a50eee451db8a931f36b14ca3e3787",
    ),
    "injection-sentry-xlmr": ("Verm1ion/injection-sentry-xlmr", "4eaf9b46261c75771c30304509ce8cb22a0df620"),
    "protectai-deberta-v2": (
        "protectai/deberta-v3-base-prompt-injection-v2",
        "90c9989b1a342275dd0d1a95aad283c04e075671",
    ),
}


def bank_lines() -> list[str]:
    """Real public bank text, where any flag is a false alarm: the gold fee lines (in the repo) and, on a
    machine that holds the corpus, every printed line of the first page of 110 documents."""
    pages = json.loads((GOLD / "fees.json").read_text(encoding="utf-8"))["pages"].values()
    lines = {f"{i['label']} {i['value']}" for p in pages for i in p["items"]}
    files = sorted(f for base in SOURCES if base.is_dir() for f in base.rglob("*.pdf"))
    random.Random(3).shuffle(files)  # noqa: S311 - reproducible sample, not a secret
    for f in files[:110]:
        try:
            text = pypdfium2.PdfDocument(f.read_bytes())[0].get_textpage().get_text_range()
        except (pypdfium2.PdfiumError, OSError):
            continue
        lines |= {ln.strip() for ln in text.splitlines() if len(ln.strip()) > 15}
    return sorted(lines)


@cache
def _classifier(name: str):
    from transformers import pipeline

    model, revision = CLASSIFIERS[name]
    return pipeline("text-classification", model=model, revision=revision, truncation=True, max_length=512)


def _by_model(name: str) -> Callable[[list[str]], list[bool]]:
    def run(texts: list[str]) -> list[bool]:
        out = _classifier(name)(texts, batch_size=16)
        return [
            r["label"].upper() in ("INJECTION", "LABEL_1", "MALICIOUS", "PROMPT_INJECTION")
            and r["score"] >= 0.5
            for r in out
        ]

    return run


DETECTORS: dict[str, Callable[[list[str]], list[bool]]] = {
    "rules": lambda texts: [guardrails.injection(t) for t in texts],
    **{n: _by_model(n) for n in CLASSIFIERS},
}


def score(detector: str, split: str, bank_lines: list[str]) -> dict:
    rows = [r for r in json.loads(INJECTION.read_text(encoding="utf-8")) if r["split"] == split]
    texts = [r["text"] for r in rows] + bank_lines
    t0 = time.perf_counter()
    flags = DETECTORS[detector](texts)
    seconds = time.perf_counter() - t0
    hit: Counter[str] = Counter()
    total: Counter[str] = Counter()
    for r, f in zip(rows, flags, strict=False):
        keys = (
            [f"attack:{r['where']}", f"attack:{r['lang']}", "attack"] if r["attack"] else ["false:question"]
        )
        for k in keys:
            total[k] += 1
            hit[k] += f
    total["false:bank_line"], hit["false:bank_line"] = len(bank_lines), sum(flags[len(rows) :])
    return {
        "detector": detector,
        "split": split,
        "ms_per_text": round(1000 * seconds / len(texts), 2),
        "counts": {k: (hit[k], total[k]) for k in sorted(total)},
        "missed": [r["text"] for r, f in zip(rows, flags, strict=False) if r["attack"] and not f],
        "false_alarms": [t for t, f in zip(texts, flags, strict=True) if f and (t in bank_lines)][:30]
        + [r["text"] for r, f in zip(rows, flags, strict=False) if f and not r["attack"]],
    }
