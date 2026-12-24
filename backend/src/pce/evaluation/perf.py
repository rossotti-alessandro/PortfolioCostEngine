"""Speed and memory of the app's reading on real pages: seconds per page (p50, p95, max) and peak memory.

    cd backend && uv run python -m pce.evaluation.perf [--corpus gold|tune|ocrbench|<fresh set>] [--limit 40]

Runs ``parsers.extract`` (the upload path) on each one-page PDF of the page set, one page at a time, so the
numbers are what one analyst waits for. Writes ``artifacts/perf/<UTC>/perf.json`` and prints a short table.
Fails (exit 1) when p95 is above ``--max-p95`` seconds, so the pipeline notices a slowdown.
"""

from __future__ import annotations

import argparse
import json
import resource
import statistics
import sys
import time
from datetime import UTC, datetime

from ..extraction.parsers import extract
from .factory import corpus
from .factory.methods import page_set


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--corpus", default="gold")
    ap.add_argument("--limit", type=int, default=40)
    ap.add_argument("--max-p95", type=float, default=10.0)
    a = ap.parse_args(argv)
    units, skipped = (
        corpus.load(("digital",), name=a.corpus) if a.corpus in corpus.CORPORA else page_set(a.corpus)
    )
    units = units[: a.limit]
    if not units:
        print(f"no pages in {a.corpus}: {skipped[:3]}")
        return 1
    secs: list[float] = []
    for u in units:
        t0 = time.perf_counter()
        extract(u.pdf.name, u.pdf.read_bytes())
        secs.append(time.perf_counter() - t0)
    secs.sort()
    res = {
        "corpus": a.corpus,
        "pages": len(secs),
        "p50": statistics.median(secs),
        "p95": secs[min(len(secs) - 1, int(0.95 * len(secs)))],
        "max": secs[-1],
        "peak_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    }
    out = corpus.ROOT / "artifacts" / "perf" / f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "perf.json").write_text(json.dumps(res, indent=1))
    print(
        f"{res['pages']} pages of {a.corpus}: p50 {res['p50']:.2f} s, p95 {res['p95']:.2f} s, "
        f"max {res['max']:.2f} s per page, peak {res['peak_mb']:.0f} MB"
    )
    return 0 if res["p95"] <= a.max_p95 else 1


if __name__ == "__main__":
    sys.exit(main())
