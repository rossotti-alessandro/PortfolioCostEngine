"""Ask any model provider for the fee figures on PUBLIC factory pages and store them (SC-21.2).

One runner for every model, through ``pce.ai.providers``: a local OpenAI-compatible server (Qwen on
llama.cpp), Claude, or Gemini. Local answers land in var/factory/stored/local/<model>/, hosted ones in
var/factory/stored/api/<model>/, where the factory's ``local:<model>`` and ``api:<model>`` steps read them.

    cd backend && uv run python -m pce.evaluation.factory.model_run --provider anthropic:claude-fable-5-2 \\
        --corpus gold --conditions digital --split heldout

The factory corpus holds only public documents, so the provider is opened with purpose "public-benchmark";
client documents never pass through here. ``--import`` loads answers produced elsewhere (for example by a
Claude session reading the page images) from a {page_id: [{label, value}]} file, for the digital copies.
"""

from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

from ...ai import providers
from . import corpus
from .local_vlm import PROMPT, page_png, parse
from .steps import API_DIR, LOCAL_DIR

MAX_TOKENS = 4000


def store_dir(provider: providers.Provider, name: str | None = None) -> Path:
    return (API_DIR if provider.hosted else LOCAL_DIR) / (name or provider.model)


def run(provider: providers.Provider, units: list[corpus.Unit], out: Path) -> int:
    """Ask the provider once per unit that has no stored answer yet; returns how many were asked."""
    out.mkdir(parents=True, exist_ok=True)
    asked = 0
    for i, u in enumerate(units, 1):
        path = out / f"{u.key}.json"
        if path.exists():
            continue
        t0 = time.perf_counter()
        c = provider.complete(PROMPT, images=[page_png(u.pdf)], max_tokens=MAX_TOKENS, step="factory.read")
        answers = parse(c.text.split("END")[0])
        rec = {
            "model": provider.name,
            "seconds": round(time.perf_counter() - t0, 1),
            "usage": {"input_tokens": c.tokens_in, "output_tokens": c.tokens_out},
            "answers": answers,
            "raw": c.text,
        }
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        asked += 1
        print(f"{i}/{len(units)} {u.key}: {len(answers)} figures, {rec['seconds']}s", flush=True)
    return asked


def import_answers(src: Path, model: str, units: list[corpus.Unit], base: Path = API_DIR) -> int:
    """Store answers from a {page_id: [{label, value}]} file for the digital copies of those pages."""
    by_page = json.loads(src.read_text(encoding="utf-8"))
    out = base / model
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    for u in units:
        if u.condition != "digital" or u.page_id not in by_page:
            continue
        answers = [{"label": a["label"], "value": str(a["value"])} for a in by_page[u.page_id]]
        rec = {"model": model, "source": src.name, "answers": answers}
        (out / f"{u.key}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        n += 1
    return n


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument(
        "--provider", help="e.g. openai:qwen3-vl-4b@http://127.0.0.1:8091/v1, anthropic:claude-fable-5-2"
    )
    ap.add_argument(
        "--import", dest="import_file", type=Path, help="{page_id: [{label, value}]} answers file"
    )
    ap.add_argument("--model", help="folder name for the answers (default: the provider's model)")
    ap.add_argument("--corpus", default="gold", choices=("ocrbench", "gold", "all"))
    ap.add_argument("--conditions", default="digital")
    ap.add_argument("--split", default="all", choices=("all", "dev", "heldout"))
    a = ap.parse_args(argv)
    units, _ = corpus.load(tuple(a.conditions.split(",")), name=a.corpus)
    units = [u for u in units if a.split == "all" or u.split == a.split]
    if a.import_file:
        if not a.model:
            ap.error("--import needs --model")
        print(f"imported {import_answers(a.import_file, a.model, units)} pages")
        return 0
    if not a.provider:
        ap.error("--provider or --import is required")
    p = providers.get(a.provider, purpose="public-benchmark")
    print(f"asked {run(p, units, store_dir(p, a.model))} pages")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
