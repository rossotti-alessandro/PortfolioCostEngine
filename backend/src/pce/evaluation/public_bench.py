"""Public-dataset benchmark of the number reader: FinTabNet tables and CORD receipt photos (SC-16.2).

Why these two: our own benchmarks use public bank documents (specimen corpus) and SYNTHETIC statements we
generated ourselves. Two outside datasets with independent ground truth check that the reader is not tuned
to our own layouts:

* **FinTabNet** (IBM, CDLA-Permissive-1.0), via ``docling-project/FinTabNet_OTSL`` on Hugging Face: table
  images cut from S&P 500 annual reports, with every cell's text. Low resolution (about 72 dpi), dense
  figures, brackets for negatives. Measures: every printed number in the table read exactly.
* **CORD v2** (NAVER Clova, CC-BY-4.0), ``naver-clova-ix/cord-v2``: 100 real phone photos of receipts
  (test split) with item prices, subtotal, tax and total. Measures: amounts read exactly, total read.

Both go through the app's own path for an uploaded picture: ``scan_upload.photos_to_pdf`` (photo cleanup),
``layout.read_pdf`` (OCR) and ``numbers.find_numbers`` (the one parser every reader uses). Gold text is
parsed by the same ``find_numbers``, so the score is about reading, not about number conventions.

Usage (from ``backend/``)::

    # once: sample rows from the downloaded parquet files into var/public-bench (needs pyarrow, eval only)
    uv run --with pyarrow python -m pce.evaluation.public_bench prepare --fintabnet <test.parquet> \
        --cord <test.parquet> --n 150
    # score both engines on every condition; writes artifacts/public-bench/<ts>/report.md and scores.json
    uv run python -m pce.evaluation.public_bench run [--engines tesseract-ocr,rapidocr] [--limit 50]

The images are third-party data: they stay in the git-ignored ``var/`` folder, never in git.
"""

from __future__ import annotations

import argparse
import io
import json
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from PIL import Image

from ..extraction import layout
from ..extraction.numbers import find_numbers
from ..scan_upload import photos_to_pdf

ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / "var" / "public-bench"
OUT = ROOT / "artifacts" / "public-bench"
SOURCES = {
    "fintabnet": "docling-project/FinTabNet_OTSL (FinTabNet, IBM, CDLA-Permissive-1.0), test split",
    "cord": "naver-clova-ix/cord-v2 (CORD v2, NAVER Clova, CC-BY-4.0), test split",
}
CORD_AMOUNT_KEYS = ("price", "unitprice", "itemsubtotal", "subtotal_price", "tax_price", "total_price")


def numbers(text: str) -> list[Decimal]:
    """Printed numbers as values, the same parse for gold and for what was read."""
    return [n.value for n in find_numbers(text)]


# ---------------------------------------------------------------------------------------------- prepare


def _cord_amounts(parse: dict | list, out: list[tuple[str, str]]) -> None:
    if isinstance(parse, list):
        for x in parse:
            _cord_amounts(x, out)
    elif isinstance(parse, dict):
        for k, v in parse.items():
            if isinstance(v, str) and k in CORD_AMOUNT_KEYS:
                out.append((k, v))
            else:
                _cord_amounts(v, out)


def prepare(fintabnet: Path | None, cord: Path | None, n: int) -> None:
    """Write ``<id>.png`` and ``gold.json`` per dataset: the first ``n`` usable rows, in file order."""
    import pyarrow.parquet as pq  # eval-only dependency: uv run --with pyarrow

    if fintabnet:
        dest = DATA / "fintabnet"
        dest.mkdir(parents=True, exist_ok=True)
        gold = {}
        for batch in pq.ParquetFile(fintabnet).iter_batches(
            batch_size=64, columns=["filename", "cells", "image"]
        ):
            for row in batch.to_pylist():
                cells = ["".join(c["tokens"]) for group in row["cells"] for c in group]
                vals = [str(v) for c in cells for v in numbers(c)]
                if len(vals) < 5:
                    continue  # a table without figures says nothing about reading figures
                key = f"ftn-{len(gold):04d}"
                (dest / f"{key}.png").write_bytes(row["image"]["bytes"])
                gold[key] = {"source": row["filename"], "numbers": vals}
                if len(gold) >= n:
                    break
            if len(gold) >= n:
                break
        (dest / "gold.json").write_text(json.dumps(gold, indent=1), encoding="utf-8")
    if cord:
        dest = DATA / "cord"
        dest.mkdir(parents=True, exist_ok=True)
        gold = {}
        for i, row in enumerate(pq.read_table(cord, columns=["image", "ground_truth"]).to_pylist()):
            parse = json.loads(row["ground_truth"])["gt_parse"]
            amounts: list[tuple[str, str]] = []
            _cord_amounts(parse, amounts)
            vals = [(k, str(v)) for k, t in amounts for v in numbers(t)[:1]]
            total = next((v for k, v in vals if k == "total_price"), None)
            if not vals:
                continue
            key = f"cord-{i:03d}"
            (dest / f"{key}.png").write_bytes(row["image"]["bytes"])
            gold[key] = {"numbers": [v for _, v in vals], "total": total}
        (dest / "gold.json").write_text(json.dumps(gold, indent=1), encoding="utf-8")


# -------------------------------------------------------------------------------------------------- run


@contextmanager
def engine(name: str):
    """Force one OCR engine for the block (the app picks RapidOCR whenever it is installed)."""
    saved = layout.ocr_engine
    layout.ocr_engine = lambda: name  # type: ignore[assignment]
    try:
        yield
    finally:
        layout.ocr_engine = saved  # type: ignore[assignment]


def _png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


CONDITIONS = {
    # as published: the bytes the dataset ships (FinTabNet about 72 dpi, CORD phone photos)
    "as_published": lambda data: data,
    # FinTabNet only: the same table at about 216 dpi, as a scanner or a PDF render would give it
    "upscaled_x3": lambda data: _png(
        (im := Image.open(io.BytesIO(data)).convert("RGB")).resize(
            (im.width * 3, im.height * 3), Image.LANCZOS
        )
    ),
}


@dataclass
class Score:
    gold: int = 0
    read: int = 0
    hit: int = 0
    docs: int = 0
    docs_all: int = 0  # every gold number read
    totals: int = 0
    totals_hit: int = 0
    seconds: float = 0.0

    def add(self, gold: list[Decimal], read: list[Decimal], total: Decimal | None) -> None:
        g, r = Counter(gold), Counter(read)
        hit = sum((g & r).values())
        self.gold += len(gold)
        self.read += len(read)
        self.hit += hit
        self.docs += 1
        self.docs_all += hit == len(gold)
        if total is not None:
            self.totals += 1
            self.totals_hit += total in r

    def row(self) -> dict:
        pct = lambda a, b: round(100 * a / b, 1) if b else None  # noqa: E731
        return {
            "docs": self.docs,
            "recall": pct(self.hit, self.gold),
            "precision": pct(self.hit, self.read),
            "all_numbers_read": pct(self.docs_all, self.docs),
            "total_read": pct(self.totals_hit, self.totals),
            "s_per_image": round(self.seconds / self.docs, 2) if self.docs else None,
        }


def read_numbers(png: bytes) -> list[Decimal]:
    pages = layout.read_pdf(photos_to_pdf([png]))
    return [v for p in pages for ln in p.lines for v in numbers(ln.text)]


def run(engines: list[str], limit: int | None, datasets: tuple[str, ...] = ("fintabnet", "cord")) -> Path:
    results: dict[str, dict] = {}
    for ds in datasets:
        gold_file = DATA / ds / "gold.json"
        if not gold_file.exists():
            continue
        gold = json.loads(gold_file.read_text(encoding="utf-8"))
        keys = sorted(gold)[:limit] if limit else sorted(gold)
        conds = ["as_published", "upscaled_x3"] if ds == "fintabnet" else ["as_published"]
        for eng in engines:
            for cond in conds:
                s = Score()
                with engine(eng):
                    for k in keys:
                        data = CONDITIONS[cond]((DATA / ds / f"{k}.png").read_bytes())
                        t0 = time.perf_counter()
                        read = read_numbers(data)
                        s.seconds += time.perf_counter() - t0
                        g = gold[k]
                        total = Decimal(g["total"]) if g.get("total") else None
                        s.add([Decimal(v) for v in g["numbers"]], read, total)
                results[f"{ds}/{eng}/{cond}"] = s.row()
                print(ds, eng, cond, results[f"{ds}/{eng}/{cond}"], flush=True)
    out = OUT / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (out / "report.md").write_text(report(results), encoding="utf-8")
    return out


def report(results: dict[str, dict]) -> str:
    lines = [
        "# Public-dataset benchmark of the number reader (SC-16.2)",
        "",
        f"Run {datetime.now(UTC):%Y-%m-%d %H:%M} UTC. Lab harness: the app's own photo upload, OCR",
        "and number parser on outside data. Exact match, no tolerance. Sources:",
        "",
        *[f"- {k}: {v}" for k, v in SOURCES.items()],
        "",
        "| Dataset / engine / condition | Images | Numbers read (recall %) | Precision % | "
        "Images fully read % | Receipt total read % | s / image |",
        "|---|---|---|---|---|---|---|",
    ]
    for k, r in results.items():
        cells = [
            r["docs"],
            r["recall"],
            r["precision"],
            r["all_numbers_read"],
            r["total_read"],
            r["s_per_image"],
        ]
        lines.append(f"| {k} | " + " | ".join("–" if c is None else str(c) for c in cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("--fintabnet", type=Path)
    p.add_argument("--cord", type=Path)
    p.add_argument("--n", type=int, default=150)
    r = sub.add_parser("run")
    r.add_argument("--engines", default="tesseract-ocr,rapidocr")
    r.add_argument("--limit", type=int)
    r.add_argument("--datasets", default="fintabnet,cord")
    a = ap.parse_args()
    if a.cmd == "prepare":
        prepare(a.fintabnet, a.cord, a.n)
    else:
        print(run(a.engines.split(","), a.limit, tuple(a.datasets.split(","))))


if __name__ == "__main__":
    main()
