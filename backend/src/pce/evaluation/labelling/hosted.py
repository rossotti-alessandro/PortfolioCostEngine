"""Score stored model page readings (hosted or local) on held-out gold pages, alone and with the app.

Each answer file is ``{page_id: [{"label": ..., "value": ...}]}``: what a model read from a PUBLIC page image
(SC-17.20 used Opus 5.5 and Fable 5.2 on the 37 held-out gold pages). A figure is pinned to a printed number
on the page; it is "sure" only when it pins to exactly one spot, otherwise it goes to review. A figure the
page does not print is never accepted. The app's own reading is the reference and the second opinion.

    uv run python -m pce.evaluation.labelling.hosted opus=../var/labelling/hosted/opus.json sonnet=...
"""

from __future__ import annotations

import argparse
import copy
import json
from collections import defaultdict
from pathlib import Path

from ...extraction.models import Fact, Review
from ..factory import corpus, steps
from ..factory.score import score_unit

FIELDS = ("gold", "correct", "accepted", "accepted_correct", "accepted_wrong", "value_found")


def as_rate(answer: dict) -> dict:
    """A "%" printed once in the column header makes the cell a rate (the app's SC-5.31 rule)."""
    v = answer["value"]
    if "%" in answer["label"] and "%" not in v and any(ch.isdigit() for ch in v):
        return {**answer, "value": v + "%"}
    return answer


def pinned(answers: list[dict], pages: list) -> list[Fact]:
    facts = steps.pin_answers([as_rate(a) for a in answers], pages)
    for f in facts:
        sure = bool(f.extra.get("pinned")) and not f.extra.get("ambiguous")
        f.review = Review(
            status="accepted" if sure else "needs_review", reasons=[] if sure else ["model_not_pinned_once"]
        )
    return facts


def second_opinion(facts: list[Fact], other: list[dict], unit: corpus.Unit, pages: list) -> list[Fact]:
    """The factory reviewer with another reading as the second model: disagreement goes to review."""
    real = steps.hosted_answers
    steps.hosted_answers = lambda pid: other if pid == unit.page_id else None
    try:
        return steps.review("hosted-agree", unit, facts, pages)
    finally:
        steps.hosted_answers = real


def app_answers(facts: list[Fact]) -> list[dict]:
    return [{"label": f.label, "value": str(f.value)} for f in facts if f.value is not None]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("readings", nargs="+", help="name=path of an answer file")
    ap.add_argument("--split", default="heldout", choices=("dev", "heldout", "all"))
    args = ap.parse_args(argv)
    readings = {
        n: json.loads(Path(p).read_text(encoding="utf-8"))
        for n, p in (r.split("=", 1) for r in args.readings)
    }
    units = [u for u in corpus.load(("digital",), name="gold")[0] if args.split in ("all", u.split)]
    totals: dict[str, dict[str, int]] = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    for u in units:
        pages = steps.read(u, "text")[0]
        app = steps.locate_production(u, pages)
        steps.check("builtin", u, app, pages)
        variants = {"app": copy.deepcopy(app)}
        for name, answers in readings.items():
            mine = answers.get(u.page_id, [])
            variants[name] = pinned(mine, pages)
            variants[f"{name} + app second opinion"] = second_opinion(
                pinned(mine, pages), app_answers(app), u, pages
            )
        for name, facts in variants.items():
            r = score_unit(u.gold, facts, pages)
            for k in FIELDS:
                totals[name][k] += r[k]
    for name, t in totals.items():
        g = t["gold"] or 1
        print(
            f"{name:32s} found {t['correct']}/{t['gold']} ({100 * t['correct'] / g:.1f}%)  "
            f"sure and right {100 * t['accepted_correct'] / g:.1f}%  "
            f"sure but wrong {t['accepted_wrong']}/{t['accepted']}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
