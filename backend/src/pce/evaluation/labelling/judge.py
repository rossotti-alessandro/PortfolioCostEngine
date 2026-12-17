"""A local language model as the judge of what kind of number each candidate is (SC-17.20).

The model runs in llama.cpp ``llama-server`` on this machine (loopback only, CPU); nothing leaves the
machine. It never writes a number: it only says whether a number the reader printed is a fee, so it cannot
invent or change a figure.

How much it is shown (``--mode``):

    number    the number with its context pieces (row, column headers, section, group row, line)
    section   the text of its section, plus the number's own context line
    page      the whole page text, numbers tagged [id], plus the number's own context line
    image     the page image (vision models), plus the number's own context line
    unsure    like "number", only for numbers a cheap decider scored between 0.2 and 0.8

One request per number, answer one token: the probability of "FEE" against "NOT" from the model's own token
probabilities is the score. The shared part of the prompt (instructions, page or section) comes first, so the
server keeps it in its cache and each further number on the page costs only its own line. With ``--codes`` the
numbers judged FEE are also asked for their fee type (a taxonomy code).

Scores are stored per unit as {unit key: [score per candidate]}, -1 = not judged.

    cd backend && uv run python -m pce.evaluation.labelling.judge --model q35-4b --mode number
"""

from __future__ import annotations

import argparse
import base64
import csv
import json
import math
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..factory.local_vlm import check_url, page_png, peak_mb
from ..realistic.universe import ROOT
from .context import Candidate

OUT = ROOT / "var" / "labelling" / "judge"
TAXONOMY = ROOT / "data" / "taxonomy" / "fee_taxonomy.csv"
MODES = ("number", "section", "page", "image", "unsure")

INSTRUCTIONS = """You read a bank, fund or insurance cost document (price list, KID, cost report, statement, \
contract) and say what kind of number a printed number is.
FEE = a fee, cost, charge, commission, cost ratio, a minimum or maximum fee, a fee rate in a tier, or a cost \
in money, including 0 values.
NOT = anything else: a return or performance scenario, an invested or example amount, a tier threshold or \
band limit (the "up to CHF 500'000" part), a price or value of a security, \
a quantity or number of contracts, interest earned, tax on gains, a date, a page, note or section number."""


def codes() -> list[tuple[str, str]]:
    with TAXONOMY.open(encoding="utf-8") as f:
        return [(r["fee_code"], r["label_en"]) for r in csv.DictReader(f)]


def context_line(c: Candidate) -> str:
    parts = [
        ("section", c.ctx["heading"]),
        ("group", c.ctx["group"]),
        ("columns", " / ".join(x for x in (c.ctx["hleft"], c.ctx["hband"] or c.ctx["hdrs"]) if x)),
        ("row", c.ctx["lineleft"] or c.ctx["row"]),
        ("after", c.ctx["right"]),
        ("line", c.ctx["line"][:160]),
    ]
    return "; ".join(f"{k}: {v}" for k, v in parts if v)


def tagged_text(cands: list[Candidate], ids: set[int], lines: list[str]) -> str:
    """Page lines with each chosen number marked "[id]number"."""
    by_line: dict[str, list[tuple[int, Candidate]]] = {}
    for i, c in enumerate(cands):
        if i in ids:
            by_line.setdefault(c.line_text, []).append((i, c))
    out = []
    for t in lines:
        cur = 0
        for i, c in sorted(by_line.get(t, []), key=lambda x: x[1].bbox[0]):
            at = t.find(c.num.text, cur)
            if at < 0:
                continue
            t = f"{t[:at]}[{i}]{t[at:]}"
            cur = at + len(f"[{i}]") + len(c.num.text)
        out.append(t)
    return "\n".join(out)


def section_of(c: Candidate, lines: list[str]) -> list[str]:
    """The lines from the number's section heading (or 25 lines above) to its own line."""
    try:
        end = lines.index(c.line_text)
    except ValueError:
        return [c.line_text]
    head = c.ctx["heading"].split(" › ")[-1] if c.ctx["heading"] else ""
    start = max(0, end - 25)
    for j in range(end, start - 1, -1):
        if head and lines[j] == head:
            start = j
            break
    return lines[start : end + 1]


def _post(url: str, body: dict) -> dict:
    req = urllib.request.Request(  # noqa: S310 - loopback host checked by check_url
        f"{check_url(url)}/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    with opener.open(req, timeout=3600) as r:
        return json.load(r)


def fee_probability(url: str, content: list[dict]) -> float:
    """P(FEE) from the first answer token's probabilities (FEE vs NOT), temperature 0, one token."""
    d = _post(
        url,
        {
            "messages": [{"role": "user", "content": content}],
            "max_tokens": 1,
            "temperature": 0,
            "logprobs": True,
            "top_logprobs": 10,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    top = d["choices"][0]["logprobs"]["content"][0]["top_logprobs"]
    fee = sum(math.exp(t["logprob"]) for t in top if t["token"].strip().upper().startswith("F"))
    no = sum(math.exp(t["logprob"]) for t in top if t["token"].strip().upper().startswith("N"))
    return fee / (fee + no) if fee + no > 0 else 0.5


def fee_code(url: str, content: list[dict]) -> str:
    d = _post(
        url,
        {
            "messages": [{"role": "user", "content": content}],
            "max_tokens": 12,
            "temperature": 0,
            "chat_template_kwargs": {"enable_thinking": False},
        },
    )
    text = d["choices"][0]["message"]["content"].strip().upper()
    known = {c for c, _ in codes()}
    return next((w for w in text.replace("|", " ").replace(",", " ").split() if w in known), "OTHER")


def prefix(
    mode: str, cands: list[Candidate], lines: list[str], ids: set[int], pdf: Path | None, c=None
) -> list:
    """The shared, cacheable first part of the prompt."""
    parts: list[dict] = []
    if mode == "image" and pdf is not None:
        b64 = base64.b64encode(page_png(pdf)).decode()
        parts.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})
    text = INSTRUCTIONS
    if mode == "page":
        text += "\n\nPage text, the numbers to judge are marked [id]:\n" + tagged_text(cands, ids, lines)
    elif mode == "section" and c is not None:
        text += "\n\nSection text:\n" + "\n".join(section_of(c, lines))
    parts.append({"type": "text", "text": text})
    return parts


def judge_unit(
    url: str,
    mode: str,
    cands: list[Candidate],
    lines: list[str],
    only: set[int] | None,
    pdf: Path | None,
    with_codes: bool,
) -> dict:
    ids = set(range(len(cands))) if only is None else only
    t0 = time.perf_counter()
    probs: dict[str, float] = {}
    kinds: dict[str, str] = {}
    shared = None if mode == "section" else prefix(mode, cands, lines, ids, pdf)
    for i in sorted(ids):
        c = cands[i]
        head = shared or prefix(mode, cands, lines, ids, pdf, c)
        ask = f"\n\nNumber [{i}] printed as {c.num.text!r}. Context: {context_line(c)}"
        q = "\nIs this number a FEE or NOT? Answer with one word: FEE or NOT."
        p = fee_probability(url, [*head, {"type": "text", "text": ask + q}])
        probs[str(i)] = round(p, 4)
        if with_codes and p >= 0.5:
            q = (
                "\nWhich fee type is it? Answer with one code from: "
                + ", ".join(f"{k} ({lab})" for k, lab in codes())
                + ", or OTHER."
            )
            kinds[str(i)] = fee_code(url, [*head, {"type": "text", "text": ask + q}])
    return {"probs": probs, "codes": kinds, "seconds": round(time.perf_counter() - t0, 1), "judged": len(ids)}


def main(argv: list[str] | None = None) -> int:
    from ..factory.steps import read
    from .run import dataset

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--mode", required=True, choices=MODES)
    ap.add_argument("--url", default="http://127.0.0.1:8091")
    ap.add_argument("--split", default="all", choices=("all", "dev", "heldout"))
    ap.add_argument(
        "--unsure-from", type=Path, help="decider scores json {unit key: [score]} for --mode unsure"
    )
    ap.add_argument("--codes", action="store_true", help="also ask the fee type of numbers judged FEE")
    ap.add_argument("--server-pid", type=int)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--parallel", type=int, default=4, help="pages in flight (server slots)")
    a = ap.parse_args(argv)
    check_url(a.url)
    unsure = json.loads(a.unsure_from.read_text()) if a.unsure_from else None
    out = OUT / f"{a.model}-{a.mode}"
    out.mkdir(parents=True, exist_ok=True)
    gold = [(u, cs) for u, cs in dataset()["gold"] if a.split == "all" or u.split == a.split][: a.limit]
    todo = [(n, u, cs) for n, (u, cs) in enumerate(gold, 1) if not (out / f"{u.key}.json").exists()]

    def one(job):
        n, u, cs = job
        pages = read(u, "text")[0]
        lines = [ln.text for pg in pages for ln in sorted(pg.lines, key=lambda ln: (ln.bbox[1], ln.bbox[0]))]
        only = None
        if a.mode == "unsure":
            sc = (unsure or {}).get(u.key, [])
            only = {i for i, s in enumerate(sc) if 0.2 < s < 0.8}
        rec = judge_unit(a.url, a.mode, cs, lines, only, u.pdf, a.codes)
        rec |= {"model": a.model, "mode": a.mode, "n": len(cs), "peak_mb": peak_mb(a.server_pid)}
        (out / f"{u.key}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        print(f"{n}/{len(gold)} {u.key}: {rec['judged']} judged, {rec['seconds']}s", flush=True)

    with ThreadPoolExecutor(a.parallel) as ex:
        list(ex.map(one, todo))
    return 0


def scores(model_mode: str, gold: list) -> dict[str, list[float]]:
    """Stored answers as decider scores per candidate (P(FEE)), -1 = not judged."""
    folder = OUT / model_mode
    out = {}
    for u, cs in gold:
        path = folder / f"{u.key}.json"
        probs = json.loads(path.read_text())["probs"] if path.exists() else {}
        out[u.key] = [probs.get(str(i), -1.0) for i in range(len(cs))]
    return out


if __name__ == "__main__":
    raise SystemExit(main())
