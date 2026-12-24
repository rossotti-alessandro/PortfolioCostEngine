"""Lab runner: ask the local vision model for the headings of benchmark pages and store them (round 5).

    llama-server -m <Qwen3VL gguf> --mmproj <mmproj> --host 127.0.0.1 --port 8092 -t 3 -c 8192
    cd backend && uv run python -m pce.evaluation.factory.vlm_context --corpus tune [page ids ...]

Answers land where ``pce.extraction.vlm_context`` reads them (PCE_VLM_CONTEXT_DIR, default
var/factory/stored/vlm-context/<document sha>-p<page>.txt); ``index.jsonl`` beside them maps each file to
its page id and records the seconds the model took. Scoring then runs with PCE_VLM_CONTEXT=cache: no model.
"""

from __future__ import annotations

import argparse
import json
import time

from ...extraction import vlm_context as vc
from ...extraction.local_server import check_url
from . import corpus, steps


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pages", nargs="*", help="page ids; default: every page of the corpus")
    ap.add_argument("--corpus", default="tune", choices=corpus.CORPORA)
    ap.add_argument("--url", default=vc.DEFAULT_URL)
    a = ap.parse_args(argv)
    check_url(a.url)
    vc.store_dir().mkdir(parents=True, exist_ok=True)
    units = {u.page_id: u for u in corpus.load(("digital",), name=a.corpus)[0]}
    for pid in a.pages or list(units):
        u = units[pid]
        data = u.pdf.read_bytes()
        pages = steps.read(u, "text")[0]
        facts = steps.locate_production(u, pages)
        if (vc.store_dir() / f"{vc.page_key(data, 1)}.txt").exists():
            continue
        t0 = time.perf_counter()
        headings = vc.read_page(data, pages[0], facts, a.url)
        rec = {
            "page": pid,
            "key": vc.page_key(data, 1),
            "numbers": len(vc.candidates(facts, 1)),
            "headings": len(headings),
            "seconds": round(time.perf_counter() - t0, 1),
        }
        with (vc.store_dir() / "index.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        print(json.dumps(rec), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
