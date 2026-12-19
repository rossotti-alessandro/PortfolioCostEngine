"""One scorecard for every FeeLens task: gold data, metric, target, today's value and its bound (SC-17.1).

The definitions and the latest measured counts live in ``data/evaluation/scorecard.json`` (committed: counts
and dates only, never document text). Each row names the command that produced it, so anyone can re-run it.
``--refresh`` reads the machine-written results of the KID gold run (``artifacts/kid-gold``), the
model factory on the held-out gold pages (``artifacts/factory``, ``--corpus gold``) and the accuracy
protocol (``artifacts/eval``) and updates their rows; the other rows are updated by hand from their
scorer's report, with the date.

Two kinds of row:
- ``min_rate``: a share that must reach the target (recall, accuracy). The one-sided 95% lower bound says
  how low the true rate could still be with this many gold items.
- ``max_errors``: a count of critical errors (a confident wrong number) that must stay under the target
  rate. The one-sided 95% upper bound (Clopper-Pearson) says how high the true error rate could be; with 0
  errors in n items it is about 3/n, so proving "under 1%" needs about 300 gold items without an error.

Gates are non-compensatory: one failed gate fails the scorecard, however good the others are. Rows with
``gate: false`` are tracked for information (outside datasets, speed without a contract).

    uv run python -m pce.evaluation.scorecard [--refresh]
Prints the table and writes artifacts/scorecard/<ts>/scorecard.md.
"""

from __future__ import annotations

import argparse
import functools
import json
import math
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
CARD = ROOT / "data" / "evaluation" / "scorecard.json"
OUT = ROOT / "artifacts" / "scorecard"
CONF = 0.95


def _binom_cdf(k: int, n: int, p: float) -> float:
    """P(X <= k) for X ~ Binomial(n, p), summed in log space so large n does not overflow."""
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    lp, lq = math.log(p), math.log1p(-p)
    lg = math.lgamma
    return min(
        1.0,
        sum(math.exp(lg(n + 1) - lg(i + 1) - lg(n - i + 1) + i * lp + (n - i) * lq) for i in range(k + 1)),
    )


def upper_bound(k: int, n: int, conf: float = CONF) -> float:
    """One-sided Clopper-Pearson upper bound on a rate after k events in n trials."""
    if n <= 0:
        return 1.0
    if k >= n:
        return 1.0
    lo, hi = k / n, 1.0
    for _ in range(60):  # bisection: the cdf falls as p grows
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if _binom_cdf(k, n, mid) > 1 - conf else (lo, mid)
    return hi


def lower_bound(k: int, n: int, conf: float = CONF) -> float:
    """One-sided Clopper-Pearson lower bound on a success rate after k successes in n trials."""
    return 1.0 - upper_bound(n - k, n, conf) if n > 0 else 0.0


def items_to_prove(target: float, conf: float = CONF) -> int:
    """Gold items needed, all without error, before the upper bound falls under ``target``."""
    return math.ceil(math.log(1 - conf) / math.log1p(-target))


def judge(row: dict) -> dict:
    """Add value, bound and verdict to one scorecard row."""
    k, n, target, low = row.get("k"), row.get("n"), row["target"], row["kind"] == "min_rate"
    if k is not None and n:
        value, bound = k / n, (lower_bound(k, n) if low else upper_bound(k, n))
    elif row.get("rate") is not None:  # a scorer that reports a rate without counts: no bound
        value, bound = row["rate"], None
    else:
        return {**row, "value": None, "bound": None, "verdict": "not run"}
    ok = value >= target if low else value <= target
    verdict = ("pass" if ok else "FAIL") if row.get("gate", True) else "tracked"
    if verdict == "pass" and bound is not None and (bound < target if low else bound > target):
        verdict = "pass, not proven"  # the point estimate is fine but the gold set is too small to prove it
    return {**row, "value": value, "bound": bound, "verdict": verdict}


def _latest(folder: Path, name: str) -> Path | None:
    runs = sorted(p for p in folder.glob(f"*/{name}") if p.is_file())
    return runs[-1] if runs else None


def refresh(card: dict) -> dict:
    """Update the rows that have a machine-written source from the latest artifacts."""
    rows = {r["id"]: r for r in card["rows"]}
    seen: set[str] = set()  # each copy of the KIDs (digital, scan, photo) from its newest run
    for src in sorted((ROOT / "artifacts" / "kid-gold").glob("*/rows.json"), reverse=True):
        res = json.loads(src.read_text(encoding="utf-8"))
        for variant in {r.get("variant", "digital") for r in res} - seen:
            seen.add(variant)
            for field in ("ongoing", "transaction"):
                got = [r for r in res if r["field"] == field and r.get("variant", "digital") == variant]
                base = f"kid_{field}" + ("" if variant == "digital" else f"_{variant}")
                for rid, outcome in ((base, "correct"), (f"{base}_wrong", "wrong")):
                    if rid in rows:
                        k = sum(r["outcome"] == outcome for r in got)
                        rows[rid].update(k=k, n=len(got), run=src.parent.name)
    if src := _latest(ROOT / "artifacts" / "realistic", "results.json"):
        res = json.loads(src.read_text(encoding="utf-8"))["rows"]
        for row in rows.values():
            if not str(row.get("source", "")).startswith("realistic:"):
                continue
            _, variant, what = row["source"].split(":")
            got = [r for r in res if r["variant"] == variant and r.get("holdings")]
            if what == "wrong_accepted":  # wrong figures the app accepted without a flag, per gold figure
                k, n = (
                    sum(r["wrong_accepted"] for r in got),
                    sum(r["holdings"][1] + r["fees"][1] for r in got),
                )
            else:
                k, n = sum(r[what][0] for r in got), sum(r[what][1] for r in got)
            row.update(k=k, n=n, run=src.parent.name)
    gold_runs = [
        f
        for f in sorted((ROOT / "artifacts" / "factory").glob("*/results.json"), reverse=True)
        if '"corpus": "gold"' in f.read_text(encoding="utf-8")[:4000]
    ]
    if gold_runs:  # the app's own pipeline on the held-out gold pages (SC-17.18)
        from .factory.run import REFERENCE

        conds = json.loads(gold_runs[0].read_text(encoding="utf-8"))["analysis"]["conditions"]
        for row in rows.values():
            if not str(row.get("source", "")).startswith("factory:gold:"):
                continue
            _, _, cond, what = row["source"].split(":")
            if cond not in conds:
                continue
            a = conds[cond]["board"][REFERENCE.name]["all"]
            k, n = (
                (a["accepted_wrong"], a["accepted_correct"] + a["accepted_wrong"])
                if what == "wrong_accepted"
                else (a["correct"], a["gold"])
            )
            row.update(k=k, n=n, run=gold_runs[0].parent.name)
    if src := _latest(ROOT / "artifacts" / "eval", "results.json"):
        stamp = src.parent.name
        for res in json.loads(src.read_text(encoding="utf-8")):
            key = f"protocol:{res['corpus']}:{res['variant']}:{res['strategy']}"
            for row in rows.values():
                if row.get("source") != key:
                    continue
                if row["metric"] == "recall":
                    row.update(k=res["correct"], n=res["gold"], run=stamp)
                elif row["metric"] == "candidate recall" and res.get("mention_gold"):
                    row.update(k=res["mention_correct"], n=res["mention_gold"], run=stamp)
                elif row["metric"] == "wrong_value":
                    row.update(k=res["wrong_value"], n=res["correct"] + res["wrong_value"], run=stamp)
    return card


def _show(x: float, unit: str | None) -> str:
    return f"{x:g} {unit}" if unit else f"{x:.1%}"


def table(card: dict) -> str:
    cols = ["Task", "Gold data", "Metric", "Target", "Today", "95% bound", "n", "Verdict", "Run"]
    head = "| " + " | ".join(cols) + " |\n" + "|---" * len(cols) + "|\n"
    lines = []
    for row in map(judge, card["rows"]):
        cmp = "≥" if row["kind"] == "min_rate" else "≤"
        unit = row.get("unit")  # a measure that is not a share (seconds): shown as printed, no bound
        fmt = functools.partial(_show, unit=unit)
        val = "–" if row["value"] is None else fmt(row["value"])
        bnd = "–" if row["bound"] is None else f"{cmp} {row['bound']:.1%}"
        cells = [row["task"], row["dataset"], row["metric"], f"{cmp} {fmt(row['target'])}", val, bnd]
        cells += [str(row.get("n") or "–"), row["verdict"], row.get("run", "–")]
        lines.append("| " + " | ".join(cells) + " |")
    return head + "\n".join(lines) + "\n"


def overall(card: dict) -> bool:
    return all(r["verdict"] in ("pass", "pass, not proven", "tracked") for r in map(judge, card["rows"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--refresh", action="store_true", help="update rows from the latest artifacts first")
    args = ap.parse_args(argv)
    card = json.loads(CARD.read_text(encoding="utf-8"))
    if args.refresh:
        card = refresh(card)
        CARD.write_text(json.dumps(card, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    md = f"# FeeLens scorecard\n\n{table(card)}\nAll gates: {'PASS' if overall(card) else 'FAIL'}\n"
    out = OUT / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    (out / "scorecard.md").write_text(md, encoding="utf-8")
    print(md)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
