"""One config, one command: every method permutation on every page set, one leaderboard.

    cd backend && uv run python -m pce.evaluation.factory.bench --config ../data/bench/factory.toml

The config names the page sets, the named methods (``methods --list``), a grid of base permutations
(text reader x context step), combiners over any methods (vote, agreement, union, confirmed extras, medoid
vote, weighted vote, learned fusion) and agent teams (``agents.py``: reader x team x model x accept rule).
Each set gets the usual report; the leaderboard ranks every method by its mean found rate over the sets that
scored it, next to sure-but-wrong and seconds per page.
Readers already stored are reused, so adding one combiner costs no new reading.
"""

from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

from . import agents, fusion, methods
from .methods import METHODS, Method

READERS = {"text": ("digital", None), "rapidocr": ("scan", "rapidocr"), "tesseract": ("scan", "tesseract")}
CONTEXT = {
    "none": {},
    "table": {"PCE_TABLE_MODEL": "on"},
    "vlm": {"PCE_VLM_CONTEXT": "on", "PCE_VLM_CONTEXT_URL": methods.VLM_URL},
    "table+vlm": {"PCE_TABLE_MODEL": "on", "PCE_VLM_CONTEXT": "on", "PCE_VLM_CONTEXT_URL": methods.VLM_URL},
}
COMBINERS = {
    "vote": lambda parts: methods.vote(*parts),
    "agree": lambda parts: methods.agree(*parts),
    "union": lambda parts: methods.union(*parts),
    "confirmed": lambda parts: methods.confirmed_union(*parts),
}
ALIAS = {  # permutations that already exist as named methods: reuse their stored output
    ("text", "none"): "app",
    ("text", "table"): "app-table",
    ("text", "vlm"): "app-vlmhead",
    ("text", "table+vlm"): "app-table-vlmhead",
    ("rapidocr", "none"): "app-scan-rapidocr",
    ("tesseract", "none"): "app-scan-tesseract",
}
LEARNED = {  # these combine the six fusion readers
    "medoid": fusion.medoid_vote,
    "weighted": fusion.weighted_vote,
    "fusion": fusion.fused(gated=False),
    "fusion-gated": fusion.fused(gated=True),
}


def grid_methods(grid: dict) -> list[str]:
    """Register one base method per reader x context: app[rapidocr,table] and so on."""
    names = []
    for reader in grid.get("reader", ["text"]):
        condition, engine = READERS[reader]
        for ctx in grid.get("context", ["none"]):
            if (reader, ctx) in ALIAS:
                names.append(ALIAS[reader, ctx])
                continue
            name = f"app[{reader},{ctx}]"
            env = dict(CONTEXT[ctx])
            if engine:
                env["PCE_OCR_ENGINE"] = engine
            if "PCE_VLM_CONTEXT" in env:  # each permutation keeps its own stored model answers
                env["PCE_VLM_CONTEXT_DIR"] = str(methods.OUT / "vlm-context" / name)
            run = methods._app if condition == "digital" else methods._app_on(condition)
            METHODS[name] = Method(
                name,
                name,
                f"App on the {reader} reading with context step {ctx}.",
                run,
                env=env,
                serial="vlm" in ctx,
                runtime=ctx == "none",
            )
            names.append(name)
    return names


def combine_methods(specs: list[dict]) -> list[str]:
    names = []
    for spec in specs:
        kind = spec["kind"]
        if kind in LEARNED:
            parts, fn = fusion.READERS, LEARNED[kind]
        else:
            parts, fn = tuple(spec["parts"]), COMBINERS[kind](spec["parts"])
        name = spec.get("name") or f"{kind}({'+'.join(parts)})"
        METHODS[name] = Method(name, name, f"{kind} over {', '.join(parts)}.", parts=parts, combine=fn)
        names.append(name)
    return names


def enumerate_methods(spec: dict) -> list[str]:
    """Every combination of the given readers: each reader as the primary with every set of ``sizes`` - 1
    others for ``vote``, every ordered pair for ``agree`` and ``union``, every ordered first, extra, judge
    for ``confirmed``. Hundreds of hybrids, scored only
    from stored readings, so they cost seconds."""
    readers, specs = spec["readers"], []
    for kind in spec.get("kinds", list(COMBINERS)):
        if kind == "confirmed":
            specs += [{"kind": kind, "parts": list(p)} for p in itertools.permutations(readers, 3)]
            continue
        for k in spec.get("sizes", [2, 3]) if kind == "vote" else [2]:  # agree and union take two
            for first in readers:
                rest = [r for r in readers if r != first]
                specs += [{"kind": kind, "parts": [first, *c]} for c in itertools.combinations(rest, k - 1)]
    return combine_methods(specs)


def leaderboard(per_set: dict[str, dict[str, dict]]) -> str:
    sets = list(per_set)
    names = sorted({n for s in per_set.values() for n in s})
    rows = []
    for n in names:
        got = [per_set[s][n] for s in sets if n in per_set[s]]
        mean = sum(g["found"] for g in got) / len(got)
        rows.append((mean, n, got))
    rows.sort(reverse=True)
    head = " | ".join(f"{s} found / sure-wrong" for s in sets)
    out = [
        f"# Method leaderboard ({datetime.now(UTC):%Y-%m-%d %H:%M} UTC)",
        "",
        "Mean found over the sets that scored the method (a slow method may cover a page sample only).",
        "",
        f"| # | Method | Mean found | {head} | s/page |",
        "|---|---|---|" + "---|" * len(sets) + "---|",
    ]
    for i, (mean, n, _) in enumerate(rows, 1):
        cells = []
        for s in sets:
            g = per_set[s].get(n)
            cells.append(f"{100 * g['found']:.1f}% / {g['sure_wrong']}" if g else "-")
        secs = [per_set[s][n]["secs"] for s in sets if n in per_set[s]]
        out.append(f"| {i} | {n} | {100 * mean:.1f}% | {' | '.join(cells)} | {sum(secs) / len(secs):.1f} |")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--config", required=True, type=Path)
    ap.add_argument("--score-only", action="store_true")
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args(argv)
    cfg = tomllib.loads(a.config.read_text())
    named = list(METHODS) if cfg.get("methods") == "all" else list(cfg.get("methods", []))
    names = named + grid_methods(cfg.get("grid", {})) + combine_methods(cfg.get("combine", []))
    if "enumerate" in cfg:
        names += enumerate_methods(cfg["enumerate"])
    reference = cfg.get("reference", "app")  # every difference in the agent table is to this method
    team_names = agents.team_methods(cfg.get("agents", []), cfg.get("models", {}))
    names += team_names
    outcomes: list[dict] = []
    answers: list[dict] = []
    per_set: dict[str, dict[str, dict]] = {}
    for set_name in cfg["sets"]:
        pdfs = cfg.get("pdfs", {}).get(set_name)
        if pdfs:
            os.environ["PCE_FRESH_PDFS"] = str(Path(pdfs).expanduser())
        else:
            os.environ.pop("PCE_FRESH_PDFS", None)
        rows = methods.run_set(set_name, names, a.workers, cfg.get("slow_pages"), a.score_only)
        per_set[set_name] = {n: methods.summary(r) for n, r in rows.items()}
        if team_names:
            units, shown = methods.page_set(set_name)[0], [n for n in names if n in rows]
            outcomes += agents.outcomes(set_name, units, shown)
            answers += agents.answers(set_name, units, [n for n in team_names if n in rows])
    out = methods.ROOT / "artifacts" / "methods" / "leaderboard"
    out.mkdir(parents=True, exist_ok=True)
    text = leaderboard(per_set) + ("\n" + agents.report(outcomes, reference) if outcomes else "")
    text += "\n" + agents.answer_report(answers) if answers else ""
    stamp = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    (out / f"{stamp}.md").write_text(text)
    (out / f"{stamp}.json").write_text(json.dumps(per_set, default=str))
    print(text, f"leaderboard: {out / f'{stamp}.md'}", sep="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
