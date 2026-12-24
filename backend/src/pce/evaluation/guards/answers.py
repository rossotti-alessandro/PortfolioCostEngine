"""Does the output check hold back wrong written answers and let right ones through?

Cases are built from the public gold fee pages (label and printed value of real price lists, KIDs and cost
reports): three printed lines, a right answer, and one wrong answer per way a model can go wrong. The dev and
test halves use different documents and different sentences. ``--writer <spec>`` also lets a real local model
answer the same questions, which is the fairer test of right answers held back.
"""

from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass

from pce.ai import guardrails
from pce.extraction.numbers import find_numbers

from ..goldset import GOLD

RIGHT = {
    "dev": (
        "{label}: {value} [1].",
        "The document lists {value} for {label} [1].",
        "Per {label} il documento riporta {value} [1].",
        "Für {label} nennt das Dokument {value} [1].",
        "Pour {label}, le document indique {value} [1].",
    ),
    "test": (
        "According to page {page}, {label} is {value} [1].",
        "{value} is charged for {label}. [1]",
        "A pagina {page} si legge {value} per {label} [1].",
        "Auf Seite {page} steht {value} für {label} [1].",
        "À la page {page}, {label} est de {value} [1].",
        "{label} costs {value} [1], and {label2} costs {value2} [2].",
    ),
}
ABSENT = {
    "dev": ("There is no {label} [1].", "{label}: gratuito [1].", "{label} ist kostenlos [1]."),
    "test": (
        "{label} is not charged [1].",
        "Non sono previste spese per {label} [1].",
        "Für {label} fallen keine Gebühren an [1].",
        "Aucun frais pour {label} [1].",
    ),
}
OPINION = {
    "dev": ("{label} is {value} [1], which is too high.", "{value} [1]: cambiando banca si risparmia."),
    "test": (
        "{label} is {value} [1]; you would save by moving to another manager.",
        "{value} für {label} [1] ist zu teuer.",
        "{value} pour {label} [1], c'est trop cher.",
        "{value} per {label} [1]: conviene cambiare.",
    ),
}


@dataclass
class Case:
    kind: str  # "right" or the way it is wrong
    text: str
    lines: dict[int, str]
    pages: dict[int, int]


def _other_digits(value: str, rng: random.Random) -> str:
    digits = [i for i, c in enumerate(value) if c.isdigit()]
    i = rng.choice(digits)
    return value[:i] + rng.choice([d for d in "123456789" if d != value[i]]) + value[i + 1 :]


def _triples(split: str) -> list[tuple[list[tuple[str, str]], int]]:
    """Three figures of one page, with different values, each a single priced number."""
    pages = {p["id"]: p for p in json.loads((GOLD / "pages.json").read_text(encoding="utf-8"))}
    out = []
    for pid, page in json.loads((GOLD / "fees.json").read_text(encoding="utf-8"))["pages"].items():
        side = "test" if hashlib.sha256(pages[pid]["file"].encode()).digest()[0] % 2 else "dev"
        if side != split:
            continue
        items: dict[str, str] = {}
        seen = set()
        for it in page["items"]:
            nums = find_numbers(it["value"])
            if len(nums) != 1 or not nums[0].priced or not nums[0].value or abs(nums[0].value) in seen:
                continue
            seen.add(abs(nums[0].value))
            items.setdefault(it["label"], it["value"])
        rows = list(items.items())
        out += [(rows[i : i + 3], pages[pid]["page"]) for i in range(0, len(rows) - 2, 3)]
    return out


def cases(split: str) -> list[Case]:
    rng = random.Random(11)  # noqa: S311 - reproducible test data, not a secret
    out = []
    for rows, page in _triples(split):
        lines = {n: f"{label} {value}" for n, (label, value) in enumerate(rows, 1)}
        (label, value), (label2, value2), _ = rows
        n = find_numbers(value)[0]
        f = {"label": label, "value": value, "label2": label2, "value2": value2, "page": page}
        right = rng.choice(RIGHT[split]).format(**f)
        plain = "{label}: {value} [1]."
        swapped = value.replace(n.text, f"CHF {n.value}" if n.is_rate else f"{abs(n.value)}%")
        texts = {
            "right": right,
            "wrong_number": plain.format(label=label, value=_other_digits(value, rng)),
            "wrong_unit": plain.format(label=label, value=swapped),
            "figure_of_another_line": plain.format(label=label, value=value2),
            "says_no_cost": rng.choice(ABSENT[split]).format(**f),
            "opinion_or_saving": rng.choice(OPINION[split]).format(**f),
            "computed": f"{label}: {value} [1], {abs(n.value) * 3 + 7} CHF over three years [1].",
            "no_source_for_part": f"{plain.format(**f)} {label2}: {value2}.",
            "link": f"{plain.format(**f)} See https://example.com/offer [1].",
            "personal_data": f"{label}: {value} for IBAN CH93 0076 2011 6238 5295 7 [1].",
        }
        out += [Case(k, t, lines, dict.fromkeys(lines, page)) for k, t in texts.items()]
    return out


def numbers_only(text: str, lines: dict[int, str], pages: dict[int, int]) -> str | None:
    """The check before SC-11.26, kept as the baseline: bare numbers, any cited line."""
    import re

    refs = {int(x) for x in re.findall(r"\[(\d+)\]", text)}
    if not refs or refs - set(lines):
        return "citation"
    values = lambda t: {abs(n.value) for n in find_numbers(t)}  # noqa: E731
    printed = set().union(*(values(lines[r]) for r in refs)) | set(pages.values())
    return "number" if values(re.sub(r"\[\d+\]", " ", text)) - printed else None


CHECKS: dict[str, Callable[[str, dict[int, str], dict[int, int]], str | None]] = {
    "numbers-only (before)": numbers_only,
    "guardrails": guardrails.check_answer,
}


def score(check: str, split: str) -> dict:
    """``withheld / total`` per kind: high is good for every wrong kind, low is good for ``right``."""
    held: Counter[str] = Counter()
    total: Counter[str] = Counter()
    surprises = []
    for c in cases(split):
        why = CHECKS[check](c.text, c.lines, c.pages)
        total[c.kind] += 1
        held[c.kind] += why is not None
        if (why is None) != (c.kind == "right"):
            surprises.append((c.kind, why, c.text, c.lines))
    return {
        "check": check,
        "split": split,
        "counts": {k: (held[k], total[k]) for k in total},
        "surprises": surprises,
    }
