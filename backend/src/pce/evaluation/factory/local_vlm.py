"""Ask a local open-weight vision model for the fee figures on each factory page; store them (SC-17.19).

The model runs in a llama.cpp ``llama-server`` on this machine (CPU only); this module only talks to a
loopback address, so a page image never leaves the machine. Answers are stored per unit (page and condition)
under var/factory/stored/local/<model>/, where the factory's ``local:<model>`` steps read them.

    cd backend && uv run python -m pce.evaluation.factory.local_vlm --model qwen3-vl-4b \\
        --corpus gold --conditions digital [--split dev] [--server-pid <pid>]

The model is asked for "label | value" lines, not JSON: small models loop less and the output is shorter.
The example lines were tuned on three dev-half gold pages only (flatex, Corner, Migros Bank).
Its figures are never trusted as they are: the factory pins each one to a printed number on the page.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from ...extraction import layout
from . import corpus
from .steps import LOCAL_DIR

LOOPBACK = {"127.0.0.1", "localhost", "::1"}
DPI = 120  # about 1000 px wide for an A4 page: enough to read table cells, cheap to encode on a CPU
MAX_TOKENS = 3000  # the densest gold page (a 4-fund fee report) prints 148 figures

PROMPT = """This page comes from a bank, fund or insurance cost document. List every fee, cost, charge, \
commission or cost-ratio figure printed on it: every cell of cost tables, including 0 values and \
minimum/maximum values. Skip returns, performance scenarios, dates, periods and page numbers.
Write one line per figure:
section or row label, column header | value
Always repeat the full row label and add the column header of the cell, even when they repeat. Example lines:
Depotgebühr, Execution Only | 0.35 %
Gesamtkosten, Laufende Kosten in % | 1,72
value = the figure exactly as printed, keeping %, currency and separators.
Write each figure once. Write END after the last line. Do not compute anything."""


class NotLoopback(ValueError):
    """The model server must run on this machine."""


def check_url(url: str) -> str:
    u = urlparse(url)
    host = u.hostname or ""
    if u.scheme != "http" or host not in LOOPBACK:
        raise NotLoopback(f"local model server must be on a loopback address, not {host!r}")
    return url.rstrip("/")


def page_png(pdf: Path) -> bytes:
    doc = layout.open_pdfium(str(pdf))
    try:
        img = doc[0].render(scale=DPI / 72).to_pil()
    finally:
        doc.close()
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def parse(text: str) -> list[dict]:
    """'label | value' lines -> answers; a value without a digit is dropped, a repeat is kept once."""
    out, seen = [], set()
    for ln in text.splitlines():
        if "|" not in ln:
            continue
        label, value = (x.strip().strip("`*-").strip() for x in ln.rsplit("|", 1))
        if not label or not any(ch.isdigit() for ch in value) or (label, value) in seen:
            continue
        seen.add((label, value))
        out.append({"label": label, "value": value})
    return out


def ask(url: str, png: bytes) -> tuple[str, dict]:
    body = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()},
                    },
                    {"type": "text", "text": PROMPT},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
        "repeat_penalty": 1.15,
        "stop": ["END"],
    }
    req = urllib.request.Request(  # noqa: S310 - http to a loopback host, checked by check_url
        f"{check_url(url)}/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    with opener.open(req, timeout=3600) as r:
        d = json.load(r)
    return d["choices"][0]["message"]["content"], d.get("usage", {})


def peak_mb(pid: int | None) -> int | None:
    """Peak resident memory of the model server, from /proc (Linux), in MB."""
    if not pid:
        return None
    for ln in Path(f"/proc/{pid}/status").read_text().splitlines():
        if ln.startswith("VmHWM:"):
            return int(ln.split()[1]) // 1024
    return None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", required=True, help="folder name for the answers, e.g. qwen3-vl-4b")
    ap.add_argument("--url", default="http://127.0.0.1:8091")
    ap.add_argument("--corpus", default="gold", choices=("ocrbench", "gold", "all"))
    ap.add_argument("--conditions", default="digital")
    ap.add_argument("--split", default="all", choices=("all", "dev", "heldout"))
    ap.add_argument("--server-pid", type=int)
    a = ap.parse_args(argv)
    check_url(a.url)
    units, _ = corpus.load(tuple(a.conditions.split(",")), name=a.corpus)
    units = [u for u in units if a.split == "all" or u.split == a.split]
    out = LOCAL_DIR / a.model
    out.mkdir(parents=True, exist_ok=True)
    for i, u in enumerate(units, 1):
        path = out / f"{u.key}.json"
        if path.exists():
            continue
        t0 = time.perf_counter()
        text, usage = ask(a.url, page_png(u.pdf))
        secs = round(time.perf_counter() - t0, 1)
        answers = parse(text)
        rec = {"model": a.model, "seconds": secs, "usage": usage, "peak_mb": peak_mb(a.server_pid)}
        path.write_text(
            json.dumps({**rec, "answers": answers, "raw": text}, ensure_ascii=False), encoding="utf-8"
        )
        print(f"{i}/{len(units)} {u.key}: {len(answers)} figures, {secs}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
