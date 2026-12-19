"""Run every pipeline permutation on every benchmark unit, compare them properly, write the report.

Usage (from backend/, after ``python3 data/specimens/tools/fetch.py`` and ``uv sync --extra rapidocr``):

    uv run python -m pce.evaluation.factory                       # default grid, all pages, 5 conditions
    uv run python -m pce.evaluation.factory --conditions digital  # one condition
    uv run python -m pce.evaluation.factory --limit 6             # smoke run on 6 pages

Writes ``artifacts/factory/<UTC-ts>/report.md`` and ``results.json`` (git-ignored: they hold labels
printed on third-party pages). Lab result: nothing here changes what the app does.
"""

# ruff: noqa: E501  (markdown table rows of the report read better unwrapped)
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import os
import subprocess
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from ...extraction.models import Fact
from ..realistic.universe import ROOT
from . import corpus, stats
from .score import CAUSES, score_unit
from .steps import CHECKERS, MODEL_SOURCES, Pipeline, production_reader, read, run, valid

READERS = ("text", "tesseract", "rapidocr")
LOCATORS = ("line", "finder", "finder-nocontext", "hosted")
REVIEWERS = ("none", "hosted-agree")
REFERENCE = Pipeline("auto", "production", "builtin")
# "safe automatic" winners: the 95% upper bound of wrong accepted on dev must stay at or below 5%, so a
# pipeline that accepts almost nothing cannot win on a lucky 0 out of 10.
MAX_WRONG_ACCEPTED_UPPER = 0.05
# ...and at least 95% of what it accepts must be a real fee figure: an accepted non-fee number (a band
# limit, an example amount) would reach the total as surely as a wrong value.
MIN_ACCEPTED_PRECISION = 0.95


def grid() -> list[Pipeline]:
    out = [REFERENCE, Pipeline("auto", "production", "builtin", "hosted-agree")]
    for r, loc, chk, rev in itertools.product(READERS, LOCATORS, CHECKERS, REVIEWERS):
        if chk != "builtin":
            out.append(Pipeline(r, loc, chk, rev))
    for m in MODEL_SOURCES:  # each stored model as locator (pinned by every reader) and as the app's reviewer
        out.append(Pipeline("auto", "production", "builtin", f"{m}-agree"))
        out.append(Pipeline("auto", "production", "builtin", f"routed:{m}"))
        out += [Pipeline(r, m, c) for r, c in itertools.product(READERS, CHECKERS) if c != "builtin"]
    return out


# ---------- execution ----------


def _read_job(args: tuple[corpus.Unit, str]) -> None:
    read(*args)


FACTS = ROOT / "var" / "factory" / "facts"


def _facts(p: Pipeline, unit: corpus.Unit) -> tuple[list[Fact], float, list]:
    """A pipeline's facts on a unit, cached: re-scoring after a scorer change then takes seconds."""
    path = FACTS / hashlib.sha256(p.name.encode()).hexdigest()[:16] / f"{unit.key}.json"
    if path.exists():
        d = json.loads(path.read_text(encoding="utf-8"))
        return [Fact.model_validate(f) for f in d["facts"]], d["seconds"], read(unit, d["reader"])[0]
    facts, secs, pages = run(p, unit)
    reader = production_reader(unit) if p.reader == "auto" else p.reader
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "pipeline": p.name,
                "reader": reader,
                "seconds": secs,
                "facts": [f.model_dump(mode="json") for f in facts],
            }
        ),
        encoding="utf-8",
    )
    return facts, secs, pages


def _unit_job(args: tuple[corpus.Unit, list[Pipeline]]) -> list[dict]:
    unit, pipes = args
    rows = []
    for p in pipes:
        if valid(p, unit):
            continue
        facts, secs, pages = _facts(p, unit)
        rows.append(
            {
                "pipeline": p.name,
                **p.stages,
                "unit": unit.key,
                "page": unit.page_id,
                "doc": unit.doc,
                "family": unit.family,
                "language": unit.language,
                "condition": unit.condition,
                "split": unit.split,
                "seconds": round(secs, 3),
                **score_unit(unit.gold, facts, pages),
            }
        )
    return rows


def execute(units: list[corpus.Unit], pipes: list[Pipeline], workers: int) -> list[dict]:
    """OCR once per unit and reader (cached), then every pipeline per unit in parallel."""
    need = {
        (u.key, r)
        for u in units
        for p in pipes
        if not valid(p, u)
        for r in {
            production_reader(u) if p.reader == "auto" else p.reader,
            *([p.checker.split(":")[1]] if p.checker.startswith("second:") else []),
        }
    }
    by_key = {u.key: u for u in units}
    tess = [(by_key[k], r) for k, r in sorted(need) if r != "rapidocr"]
    with ProcessPoolExecutor(workers) as pool:  # Tesseract is single-threaded: one page per core
        list(pool.map(_read_job, tess, chunksize=4))
    for k, r in sorted(need):  # RapidOCR already uses every core: one page at a time
        if r == "rapidocr":
            read(by_key[k], r)
    rows: list[dict] = []
    with ProcessPoolExecutor(workers) as pool:
        for got in pool.map(_unit_job, [(u, pipes) for u in units]):
            rows += got
    return rows


# ---------- aggregation ----------

SUMS = (
    "gold",
    "predicted",
    "accepted",
    "correct",
    "greedy_correct",
    "value_found",
    "lenient",
    "accepted_correct",
    "wrong_value",
    "accepted_wrong",
    "misread",
    "accepted_misread",
    "missing_as_zero",
    "bbox_checked",
    "bbox_hits",
    *(f"cause_{c}" for c in CAUSES),
)


def aggregate(rows: list[dict]) -> dict:
    t = {k: sum(r.get(k, 0) for r in rows) for k in SUMS}
    docs: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        d = docs[r["doc"]]
        d[0] += r["correct"]
        d[1] += r["gold"]
        d[2] += r["accepted_correct"]
    g, n_acc_match = t["gold"], t["accepted_correct"] + t["accepted_wrong"]
    rate = lambda a, b: a / b if b else None  # noqa: E731
    secs = sorted(r["seconds"] / 1 for r in rows)
    return {
        **t,
        "units": len(rows),
        "docs": len(docs),
        "recall": rate(t["correct"], g),
        "recall_ci": stats.cluster_bootstrap([(a, b) for a, b, _ in docs.values()]),
        "greedy_recall": rate(t["greedy_correct"], g),
        "value_recall": rate(t["value_found"], g),
        "lenient_recall": rate(t["lenient"], g),
        "auto_recall": rate(t["accepted_correct"], g),
        "auto_recall_ci": stats.cluster_bootstrap([(c, b) for _, b, c in docs.values()]),
        "precision": rate(t["correct"], t["predicted"]),
        "accepted_precision": rate(t["accepted_correct"], t["accepted"]),
        # clean copies only (both boxes known): a wrong number read at the gold figure's own spot
        "misread_accepted": rate(t["accepted_misread"], n_acc_match) if t["bbox_checked"] else None,
        "wrong_accepted": rate(t["accepted_wrong"], n_acc_match),
        "wrong_accepted_ci": stats.wilson(t["accepted_wrong"], n_acc_match),
        "review_share": rate(t["predicted"] - t["accepted"], t["predicted"]),
        "bbox_hit": rate(t["bbox_hits"], t["bbox_checked"]),
        "s_per_page": secs[len(secs) // 2] if secs else None,
    }


def paired(ref: list[dict], cand: list[dict], field: str = "hits") -> dict | None:
    """Candidate vs reference on the same gold figures of the same units: McNemar + document bootstrap."""
    by_unit = {r["unit"]: r for r in ref}
    b = c = 0
    docs: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
    for r in cand:
        o = by_unit.get(r["unit"])
        if o is None:
            continue
        for x, y in zip(o[field], r[field], strict=True):
            b += x == "0" and y == "1"
            c += x == "1" and y == "0"
        d = docs[r["doc"]]
        d[0] += o[field].count("1")
        d[1] += r[field].count("1")
        d[2] += len(r[field])
    if not docs:
        return None
    diff = stats.paired_bootstrap([tuple(v) for v in docs.values()])
    return {
        "only_candidate": b,
        "only_reference": c,
        "p": stats.mcnemar_exact(b, c),
        "diff": diff[0],
        "diff_ci": diff[1:],
    }


def analyse(rows: list[dict]) -> dict:
    """Leaderboards per condition, paired tests vs the app, winners picked on dev and checked on held-out."""
    out: dict = {"conditions": {}, "families": {}, "ablation": {}}
    by = defaultdict(list)
    for r in rows:
        by[(r["condition"], r["pipeline"])].append(r)
    conditions = sorted({r["condition"] for r in rows}, key=corpus.CONDITIONS.index)
    for cond in conditions:
        names = sorted({p for c, p in by if c == cond})
        ref = by.get((cond, REFERENCE.name), [])
        board = {}
        for name in names:
            rs = by[(cond, name)]
            board[name] = {
                "all": aggregate(rs),
                "dev": aggregate([r for r in rs if r["split"] == "dev"]),
                "heldout": aggregate([r for r in rs if r["split"] == "heldout"]),
                "stages": {k: rs[0][k] for k in ("reader", "locator", "checker", "reviewer")},
                "vs_app": paired(ref, rs) if name != REFERENCE.name else None,
                "vs_app_auto": paired(ref, rs, "acc_hits") if name != REFERENCE.name else None,
                "hosted": "hosted" in name,
            }
        tested = [n for n in board if board[n]["vs_app"]]
        for key in ("vs_app", "vs_app_auto"):
            adj = stats.holm([board[n][key]["p"] for n in tested])
            for n, a in zip(tested, adj, strict=True):
                board[n][key]["p_holm"] = a
        out["conditions"][cond] = {"board": board, "winners": winners(board)}
    # winner per document family (all conditions pooled per pipeline is unfair: compare within condition)
    for (cond, name), rs in by.items():
        for fam in {r["family"] for r in rs}:
            a = aggregate([r for r in rs if r["family"] == fam])
            out["families"].setdefault(fam, {}).setdefault(cond, {})[name] = {
                k: a[k] for k in ("recall", "auto_recall", "wrong_accepted", "gold", "docs")
            }
    return out


def _local(name: str, board: dict) -> bool:
    return not board[name]["hosted"]


def winners(board: dict) -> dict:
    """Chosen on the dev half only, then reported on the held-out half (no peeking at held-out)."""

    def pick(metric: str, ok) -> str | None:
        cands = [n for n in board if ok(n) and board[n]["dev"][metric] is not None]
        return max(
            cands,
            key=lambda n: (
                board[n]["dev"][metric],
                board[n]["dev"]["auto_recall"] or 0,
                -(board[n]["dev"]["wrong_accepted"] or 0),
                -(board[n]["dev"]["s_per_page"] or 0),
            ),
            default=None,
        )

    def safe(n: str) -> bool:
        ci95 = board[n]["dev"]["wrong_accepted_ci"]
        ap = board[n]["dev"]["accepted_precision"]
        return (
            ci95 is not None
            and ci95[1] <= MAX_WRONG_ACCEPTED_UPPER
            and ap is not None
            and ap >= MIN_ACCEPTED_PRECISION
        )

    return {
        "most_found_local": pick("recall", lambda n: _local(n, board)),
        "safest_automatic_local": pick("auto_recall", lambda n: _local(n, board) and safe(n)),
        "most_found_any": pick("recall", lambda n: True),
        "safest_automatic_any": pick("auto_recall", safe),
    }


def ablation(rows: list[dict], best: str, cond: str) -> list[dict]:
    """Why the winner wins: swap one stage at a time, keep the others, and watch recall and errors move."""
    by = defaultdict(list)
    for r in rows:
        if r["condition"] == cond:
            by[(r["reader"], r["locator"], r["checker"], r["reviewer"])].append(r)
    base = next((k for k, v in by.items() if v[0]["pipeline"] == best), None)
    if base is None:
        return []
    out = []
    for i, stage in enumerate(("reader", "locator", "checker", "reviewer")):
        for k in sorted({k for k in by if all(k[j] == base[j] for j in range(4) if j != i)}):
            a = aggregate(by[k])
            out.append(
                {
                    "stage": stage,
                    "choice": k[i],
                    "is_winner": k == base,
                    **{
                        m: a[m]
                        for m in ("recall", "auto_recall", "wrong_accepted", "review_share", "s_per_page")
                    },
                }
            )
    return out


# ---------- report ----------


def pct(x: float | None, d: int = 1) -> str:
    return "–" if x is None else f"{100 * x:.{d}f}%"


def ci(c: tuple | list | None) -> str:
    return "" if not c else f" [{100 * c[0]:.0f}–{100 * c[1]:.0f}]"


DEFINITIONS = """\
| Measure | Plain meaning | Rule |
|---|---|---|
| **Found (label+value)** | The figure is among the pipeline's outputs with the right label and the exact value | Protocol pairing rule (same page, half the label words, rate only vs rate, Decimal value equal), best one-to-one pairing (maximum matching), so extra look-alike rows are not punished |
| Protocol greedy | The same rule with the scorecard's greedy pairing (gold figures in order, first fitting fact) | Order-dependent; this is the "candidate recall" of the scorecard (75.9% on 11 Dec, whole documents) |
| Value seen | The exact value appears somewhere in the outputs, label ignored | Upper bound of what a better labeller could reach |
| Lenient (Nov lab) | Same magnitude and half the label words, value matched first, any unit | The rule behind the November "87-90% found" |
| **Automatic** | Found with the right value AND not flagged for review: enters the total with no person | What saves analyst time |
| **Wrong accepted** | Of the figures the pipeline accepted and matched to a gold label, share with a wrong value | The dangerous error: a confident wrong number. 95% Wilson interval |
| Misread accepted | Part of "wrong accepted" where the wrong number sits at the gold figure's own spot (a true misread); the rest are missed figures matched to a look-alike row | Clean copies only (needs both boxes) |
| Accepted precision | Of the outputs accepted without review, share that are a gold figure with its value | An accepted output that is not a gold figure would reach the total unchecked |
| Precision | Correct outputs / all outputs | Low precision costs review time |
| Review share | Outputs a person must confirm | |
| Missing as zero | A "0" where the page prints a different figure or none | Must be 0 (product rule) |
| s/page | Median seconds per page, 4 CPU cores, OCR included | |

Intervals in brackets are 95% and resample documents, not figures (figures on one page fail together).
"vs app" is a paired comparison on the same figures: exact McNemar test, Holm-corrected over all pipelines
of the condition, and the document-bootstrap interval of the difference in points."""


def sig(v: dict | None) -> str:
    """Difference vs the app in points, its interval, and * when significant after Holm correction."""
    if v is None:
        return "ref"
    return f"{100 * v['diff']:+.1f}{ci(v['diff_ci'])}" + (" *" if v["p_holm"] < 0.05 else "")


def _row(name: str, b: dict) -> str:
    a = b["all"]
    vs = b["vs_app"]
    va = b["vs_app_auto"]
    return (
        f"| {name} | {pct(a['recall'])}{ci(a['recall_ci'])} | {pct(a['greedy_recall'])} | {pct(a['value_recall'])} | {pct(a['lenient_recall'])} | "
        f"{pct(a['auto_recall'])}{ci(a['auto_recall_ci'])} | {pct(a['wrong_accepted'])}{ci(a['wrong_accepted_ci'])} | "
        f"{pct(a['misread_accepted'])} | {pct(a['accepted_precision'])} | "
        f"{pct(a['precision'])} | {pct(a['review_share'], 0)} | {a['missing_as_zero']} | "
        f"{a['s_per_page']:.2f} | {sig(vs)} | {sig(va)} |"
    )


def report(rows: list[dict], res: dict, meta: dict, top: int = 12) -> str:
    L = [f"# Model factory report, {meta['date']} (LAB, not the app's live numbers)", ""]
    L += [
        f"Commit `{meta['commit']}`. {meta['units']} units = {meta['pages']} hand-checked public pages "
        f"({meta['docs']} documents, {meta['gold']} gold figures per condition) x conditions "
        f"{', '.join(meta['conditions'])}. {meta['pipelines']} pipelines in the grid, "
        f"{len(rows)} pipeline-unit runs. Dev/held-out split by document (SHA-256 of the file name).",
        "",
    ]
    if meta["skipped"]:
        L += [f"Skipped {len(meta['skipped'])} pages (never scored): " + "; ".join(meta["skipped"]), ""]
    L += [
        "Hosted-model rows reuse stored answers of a hosted vision model on these PUBLIC pages (13 Nov 2026), "
        "clean copies only. Not usable on client documents until Ale and Safe Capital approve. The gold labels "
        "and the hosted answers were written by Claude models: label matching may favour the hosted rows "
        "slightly; values are checked against the printed page.",
        "",
        "## What the measures mean",
        "",
        DEFINITIONS,
        "",
    ]
    head = (
        "| Pipeline (reader › locator › checker › reviewer) | Found | Protocol greedy | Value seen | Lenient | Automatic | "
        "Wrong accepted | Misread accepted | Accepted precision | Precision | Review | Miss=0 | s/page | Found vs app (pts) | Automatic vs app (pts) |\n"
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"
    )
    for cond, c in res["conditions"].items():
        board = c["board"]
        L += [f"## Condition: {cond}", ""]
        w = c["winners"]
        L += ["**Winners** (picked on dev documents, numbers below are the held-out documents):", ""]
        for label, key in (
            ("Most figures found, local only", "most_found_local"),
            (
                "Most automatic and safe (wrong accepted ≤5% at the 95% bound, accepted precision ≥95%), local only",
                "safest_automatic_local",
            ),
            ("Most found, hosted allowed (public pages only)", "most_found_any"),
            ("Most automatic and safe, hosted allowed", "safest_automatic_any"),
        ):
            n = w[key]
            if not n:
                L.append(f"- {label}: none qualifies on the dev documents.")
            else:
                h = board[n]["heldout"]
                L.append(
                    f"- {label}: **{n}**. Held-out: found {pct(h['recall'])}{ci(h['recall_ci'])}, "
                    f"automatic {pct(h['auto_recall'])}, wrong accepted {pct(h['wrong_accepted'])} "
                    f"({h['docs']} documents)."
                )
        ref = board.get(REFERENCE.name)
        if ref:
            h = ref["heldout"]
            L.append(
                f"- The app today ({REFERENCE.name}) held-out: found {pct(h['recall'])}, automatic "
                f"{pct(h['auto_recall'])}, wrong accepted {pct(h['wrong_accepted'])}."
            )
        L += ["", f"Top {top} by found, then the app and the winners (all documents):", "", head]
        order = sorted(board, key=lambda n: -(board[n]["all"]["recall"] or 0))
        show = list(dict.fromkeys(order[:top] + [REFERENCE.name] + [v for v in w.values() if v]))
        L += [_row(n, board[n]) for n in show if n in board]
        L.append("")
        for n in dict.fromkeys([REFERENCE.name, w["most_found_local"], w["safest_automatic_local"]]):
            if n and n in board:
                a = board[n]["all"]
                L.append(
                    f"Where figures are lost, {n}: "
                    + ", ".join(f"{k.replace('_', ' ')} {a['cause_' + k]}" for k in CAUSES)
                    + f" (of {a['gold']})."
                )
        L.append("")
        abl = ablation(rows, w["most_found_local"], cond) if w["most_found_local"] else []
        if abl:
            L += [
                f"Why: swap one stage of **{w['most_found_local']}**, keep the rest (all documents):",
                "",
                "| Stage | Choice | Found | Automatic | Wrong accepted | Review | s/page |",
                "|---|---|---|---|---|---|---|",
            ]
            L += [
                f"| {x['stage']} | {'**' + x['choice'] + '**' if x['is_winner'] else x['choice']} | {pct(x['recall'])} | "
                f"{pct(x['auto_recall'])} | {pct(x['wrong_accepted'])} | {pct(x['review_share'], 0)} | "
                f"{(x['s_per_page'] or 0):.2f} |"
                for x in abl
            ]
            L.append("")
    L += [
        "## Best local pipeline per document family and condition (found; n = gold figures, small n = weak)",
        "",
        "| Family | " + " | ".join(res["conditions"]) + " |",
        "|---|" + "---|" * len(res["conditions"]),
    ]
    for fam in sorted(res["families"]):
        cells = []
        for cond in res["conditions"]:
            opts = {n: v for n, v in res["families"][fam].get(cond, {}).items() if "hosted" not in n}
            if not opts:
                cells.append("–")
                continue
            best = max(opts, key=lambda n: opts[n]["recall"] or 0)
            app = opts.get(REFERENCE.name, {}).get("recall")
            cells.append(f"{best} {pct(opts[best]['recall'], 0)} (app {pct(app, 0)}, n={opts[best]['gold']})")
        L.append(f"| {fam} | " + " | ".join(cells) + " |")
    L += [
        "",
        "## Limits",
        "",
        f"- {meta['pages']} public pages from {meta['docs']} documents: enough to rank pipelines and see large gaps; "
        "not enough to "
        "prove an error rate below 1% (that needs about 300 error-free figures per condition).",
        "- Scans and photos are simulated from the clean pages (same degraders as the realistic benchmark).",
        "- No real Swiss or Italian client statements are in the gold set yet (biggest open risk).",
        "- Gold figures were labelled by Claude and spot-checked against the rendered page; Ale's 10% check is open.",
        "- Ledger-level 'counted' recall (what enters the total) is measured by `pce.evaluation`, not here.",
    ]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--conditions", default=",".join(corpus.CONDITIONS))
    ap.add_argument("--limit", type=int, default=None, help="first N pages only (smoke run)")
    ap.add_argument("--corpus", choices=corpus.CORPORA, default="ocrbench", help="page set (gold = SC-17.18)")
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--out", type=Path, default=ROOT / "artifacts" / "factory")
    ap.add_argument(
        "--reuse",
        type=Path,
        default=None,
        help="results.json of an earlier run: keep its rows for the conditions not run now",
    )
    args = ap.parse_args(argv)
    os.environ.setdefault("OMP_THREAD_LIMIT", "1")
    t0 = time.time()
    conds = tuple(c for c in args.conditions.split(",") if c)
    units, skipped = corpus.load(conds, args.limit, args.corpus)
    pipes = grid()
    rows = execute(units, pipes, args.workers)
    if args.reuse:
        old = json.loads(args.reuse.read_text())["rows"]
        rows += [r for r in old if r["condition"] not in conds]
        conds = tuple(c for c in corpus.CONDITIONS if any(r["condition"] == c for r in rows))
    res = analyse(rows)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607  (lab tool, git on PATH)
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    ).stdout.strip()
    pages = {u.page_id: u for u in units}
    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "commit": commit,
        "units": len({r["unit"] for r in rows}),
        "pages": len(pages),
        "docs": len({u.doc for u in pages.values()}),
        "gold": sum(len(u.gold) for u in pages.values()),
        "conditions": list(conds),
        "pipelines": len(pipes),
        "corpus": args.corpus,
        "skipped": skipped,
        "reused_from": str(args.reuse.parent.name) if args.reuse else None,
        "minutes": round((time.time() - t0) / 60, 1),
    }
    folder = args.out / stamp
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "results.json").write_text(
        json.dumps({"meta": meta, "analysis": res, "rows": rows}, default=str)
    )
    (folder / "report.md").write_text(report(rows, res, meta), encoding="utf-8")
    print(f"{len(rows)} runs in {meta['minutes']} min -> {folder / 'report.md'}")
    return 0
