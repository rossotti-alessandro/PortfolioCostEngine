"""Run the masking and guardrail benchmark and print one Markdown table per part.

    uv run python -m pce.evaluation.guards                       # rules and the shipped model
    uv run python -m pce.evaluation.guards --masking rules rules+privacy-filter --sets gretel-test
    uv run python -m pce.evaluation.guards --injection rules wolf-defender-small --masking --answers

Parts: ``--masking`` setups, ``--sets`` for them, ``--injection`` detectors, ``--answers`` checks. A part
given with no name is skipped. Compared models are downloaded on first use; none of this touches client data.
"""

from __future__ import annotations

import argparse
import random

from . import answers, injection, masking


def _table(rows: list[dict], first: str, columns: list[str]) -> str:
    out = [f"| {first} | " + " | ".join(columns) + " |", "|---" * (len(columns) + 1) + "|"]
    for r in rows:
        cells = [
            f"{a}/{b} ({a / b:.0%})" if b else "-" for a, b in (r["counts"].get(c, (0, 0)) for c in columns)
        ]
        out.append(f"| {r['name']} | " + " | ".join(cells) + " |")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(prog="pce.evaluation.guards")
    ap.add_argument("--masking", nargs="*", choices=masking.SETUPS, default=["rules", "rules+gliner2"])
    ap.add_argument("--sets", nargs="+", choices=masking.SETS, default=["synthetic", "gretel-test"])
    ap.add_argument("--injection", nargs="*", choices=injection.DETECTORS, default=["rules"])
    ap.add_argument("--answers", nargs="*", choices=answers.CHECKS, default=list(answers.CHECKS))
    ap.add_argument("--split", choices=("dev", "test"), default="test")
    a = ap.parse_args()
    for dataset in a.sets if a.masking else []:
        rows = [masking.score(s, dataset) for s in a.masking]
        for r in rows:
            r["name"] = f"{r['setup']} ({r['seconds_per_document']} s/doc)"
        kinds = [k for k in rows[0]["counts"] if ":" not in k]
        print(f"\n## Masking, {dataset}: fully hidden\n\n{_table(rows, 'Setup', kinds)}")
        rest = [k for k in rows[0]["counts"] if ":" in k]
        print(f"\nBy language, and company names and dates left readable\n\n{_table(rows, 'Setup', rest)}")
    if a.injection:
        lines = injection.bank_lines()
        sample = random.Random(1).sample(lines, min(800, len(lines)))  # noqa: S311 - the models are slow
        rows = [injection.score(d, a.split, lines if d == "rules" else sample) for d in a.injection]
        for r in rows:
            r["name"] = f"{r['detector']} ({r['ms_per_text']} ms)"
        print(f"\n## Input guard, {a.split}: flagged\n\n{_table(rows, 'Detector', list(rows[0]['counts']))}")
    if a.answers:
        rows = [{**answers.score(c, a.split), "name": c} for c in a.answers]
        print(f"\n## Output guard, {a.split}: withheld\n\n{_table(rows, 'Check', list(rows[0]['counts']))}")


if __name__ == "__main__":
    main()
