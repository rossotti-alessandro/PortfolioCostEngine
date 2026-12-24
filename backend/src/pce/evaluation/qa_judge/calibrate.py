r"""How far can the QA judge be trusted? (SC-9.15)

    uv run python -m pce.evaluation.qa_judge.calibrate <planted run> --plants <plants.json> \
        [--audit <audit.json>]

The tester writes known errors into the recorded screens (``PCE_QA_PLANT``); the judge is not told. A plant is
found when a finding of the same configuration and functionality matches its ``seen`` pattern.
``audit.json`` maps each finding of a normal run to ``real``, ``taste`` or ``false`` after a look in the data.
Both rates come with one-sided 95% bounds, because a few dozen cases prove little.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from pydantic import BaseModel

from ..scorecard import lower_bound, upper_bound
from .__main__ import Verdict, configs
from .checks import Finding
from .rubric import FUNCTIONALITIES


class Plant(BaseModel):
    id: str
    kind: str  # number, missing, privacy, language, layout, ...
    config: str
    step: str
    find: str
    replace: str | None = None
    style: str | None = None
    seen: str  # pattern a finding must match to count as "found it"
    why: str


def match(p: Plant, findings: list[Finding]) -> Finding | None:
    own = next((f for f in FUNCTIONALITIES if p.step in f.steps), None)
    steps = set(own.steps) if own else {p.step}
    return next(
        (x for x in findings if x.config == p.config and x.step in steps and re.search(p.seen, x.what, re.I)),
        None,
    )


def rate(k: int, n: int) -> str:
    if not n:
        return "none measured"
    return f"{k}/{n} = {100 * k / n:.0f}% [{100 * lower_bound(k, n):.0f}-{100 * upper_bound(k, n):.0f}]"


def calibrate(run: Path, plants: list[Plant], audit: dict[str, str]) -> str:
    landed: set[str] = set()
    for c in configs(run):
        landed |= set(json.loads((c / "steps.json").read_text()).get("planted", []))
    checks = [Finding(**x) for x in json.loads((run / "checks.json").read_text())]
    judged = [
        x
        for p in sorted((run / "verdicts").glob("*.json"))
        for x in Verdict.model_validate_json(p.read_text()).findings
    ]
    rows, by_kind, hits = [], {}, 0
    used = [p for p in plants if p.id in landed]
    for p in used:
        by_judge, by_check = match(p, judged), match(p, checks)
        hits += bool(by_judge)
        k, n = by_kind.get(p.kind, (0, 0))
        by_kind[p.kind] = (k + bool(by_judge), n + 1)
        rows.append(
            f"| {p.id} | {p.kind} | {p.config} {p.step} | {p.why} "
            f"| {by_judge.severity if by_judge else 'MISSED'} "
            f"| {'yes' if by_check else 'no'} |"
        )
    n = Counter(audit.values())
    skipped = ", ".join(sorted({p.id for p in plants} - landed)) or "none"
    return "\n".join(
        [
            "# Judge calibration",
            "",
            f"- Planted errors found by the judge: **{rate(hits, len(used))}** (95% bounds)",
            *(f"  - {kind}: {rate(*kn)}" for kind, kn in sorted(by_kind.items())),
            f"- Findings that are real: **{rate(n['real'], sum(n.values()))}**",
            f"- The rest: {n['taste']} a matter of taste, {n['false']} false",
            f"- Not planted (text not on the screen): {skipped}",
            "",
            "| Plant | Kind | Where | Error | Judge | Checks |",
            "|---|---|---|---|---|---|",
            *rows,
            "",
        ]
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path)
    ap.add_argument("--plants", type=Path, required=True)
    ap.add_argument("--audit", type=Path)
    a = ap.parse_args()
    plants = [Plant(**p) for p in json.loads(a.plants.read_text())]
    md = calibrate(a.run, plants, json.loads(a.audit.read_text()) if a.audit else {})
    (a.run / "calibration.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
