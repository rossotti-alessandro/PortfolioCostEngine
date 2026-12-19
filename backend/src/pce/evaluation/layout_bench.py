"""Layout bench: is each line's region, heading and table membership right, against human labels (SC-5.37).

Ground truth is **DocLayNet v1.2** (IBM, CDLA-Permissive-1.0), ``docling-project/DocLayNet-v1.2`` on
Hugging Face, test split: real pages from annual reports, tenders and laws, each with the original one-page
PDF and boxes drawn by trained annotators (Page-header, Page-footer, Section-header, Title, Table, Text...).

Every page goes through the app's own path: ``layout.read_pdf`` on the embedded PDF, then
``structure.build``. Each line read is labelled by the human box that holds its centre (DocLayNet boxes are
in a 1025 x 1025 image stretched from the page). Line-level precision and recall per class, with
Clopper-Pearson 95% bounds, split by document so a layout never sits in both halves: ``dev`` (tuned on)
and ``held-out`` (never looked at while tuning).

Classes scored: ``header/footer`` (Page-header, Page-footer), ``heading`` (Section-header, Title),
``table`` (Table). A single page cannot show repetition, so header/footer here rests on position and page
numbers only; multi-page documents also use repetition, which makes this a floor.

Usage (from ``backend/``)::

    # once: select pages from downloaded test parquet files into var/layout-bench (pyarrow, eval only)
    uv run --with pyarrow python -m pce.evaluation.layout_bench prepare <test-0000*.parquet ...>
    # score; writes artifacts/layout-bench/<ts>/report.md and scores.json
    uv run python -m pce.evaluation.layout_bench run [--category financial_reports] [--step 4] [--vision]

The pages are third-party data: they stay in the git-ignored ``var/`` folder, never in git.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

from ..extraction import regions
from ..extraction.layout import PageInfo, read_pdf
from ..extraction.structure import DocStructure, build
from .scorecard import lower_bound, upper_bound

ROOT = Path(__file__).resolve().parents[4]
DATA = ROOT / "var" / "layout-bench"
OUT = ROOT / "artifacts" / "layout-bench"
SOURCE = "docling-project/DocLayNet-v1.2 (DocLayNet, IBM, CDLA-Permissive-1.0), test split"
CATEGORIES = ("financial_reports", "government_tenders", "laws_and_regulations")
# DocLayNet class ids -> the class this bench scores
GOLD = {5: "header/footer", 6: "header/footer", 8: "heading", 11: "heading", 9: "table"}
CLASSES = ("header/footer", "heading", "table")
COCO = 1025.0


def half(filename: str) -> str:
    """Split by source document, not by page, so one report's layout never sits in both halves."""
    return "dev" if hashlib.sha256(filename.encode()).digest()[0] % 2 == 0 else "held-out"


def prepare(parquets: list[Path]) -> int:
    import pyarrow.parquet as pq  # eval-only, via `uv run --with pyarrow`

    (DATA / "pdf").mkdir(parents=True, exist_ok=True)
    n = 0
    with (DATA / "labels.jsonl").open("w", encoding="utf-8") as out:
        for path in parquets:
            f = pq.ParquetFile(path)
            for g in range(f.metadata.num_row_groups):
                for r in f.read_row_group(
                    g, columns=["bboxes", "category_id", "metadata", "pdf"]
                ).to_pylist():
                    m = r["metadata"]
                    if m["doc_category"] not in CATEGORIES:
                        continue
                    (DATA / "pdf" / f"{m['page_hash']}.pdf").write_bytes(r["pdf"])
                    out.write(json.dumps({"meta": m, "boxes": r["bboxes"], "cats": r["category_id"]}) + "\n")
                    n += 1
    return n


def gold_class(page: PageInfo, bbox: tuple[float, float, float, float], label: dict) -> str:
    """Class of the smallest human box holding the line's centre; "text" when none of the scored ones."""
    m = label["meta"]
    # boxes are drawn on the page as printed (crop box); the PDF may carry a larger media box around it
    ow, oh = m["original_width"], m["original_height"]
    dx, dy = (page.width - ow) / 2, (page.height - oh) / 2
    cx = ((bbox[0] + bbox[2]) / 2 - dx) * COCO / ow
    cy = ((bbox[1] + bbox[3]) / 2 - dy) * COCO / oh
    best, area = "text", float("inf")
    for (x, y, w, h), cat in zip(label["boxes"], label["cats"], strict=True):
        if x <= cx <= x + w and y <= cy <= y + h and w * h < area:
            best, area = GOLD.get(cat, "text"), w * h
    return best


def predicted(ds: DocStructure, page: int, segment: int) -> str:
    info = ds.lines.get((page, segment))
    if info is None or info.region != "body":
        return "header/footer" if info is not None else "text"
    if info.table is not None:
        return "table"
    if info.heading is not None:
        return "heading"
    return "text"


def score_page(label: dict, vision: bool = False) -> list[tuple[str, str]]:
    """(gold, predicted) for every line segment read on the page (a line read across two page columns is
    two segments, each scored where it sits)."""
    data = (DATA / "pdf" / f"{label['meta']['page_hash']}.pdf").read_bytes()
    pages = read_pdf(data)
    if not pages:
        return []
    ds = build(pages, regions.detect_pdf(data) if vision else None)
    p = pages[0]
    out = []
    for (page, seg), (line, a, b) in sorted(ds.origin.items()):
        box = p.lines[line].bbox_of(p.lines[line].cells[a:b])
        out.append((gold_class(p, box, label), predicted(ds, page, seg)))
    return out


def metrics(pairs: list[tuple[str, str]]) -> dict:
    out = {}
    for cls in CLASSES:
        tp = sum(1 for g, p in pairs if g == cls and p == cls)
        gold = sum(1 for g, _ in pairs if g == cls)
        pred = sum(1 for _, p in pairs if p == cls)
        out[cls] = {
            "gold": gold,
            "predicted": pred,
            "recall": tp / gold if gold else None,
            "recall_95": [lower_bound(tp, gold), upper_bound(tp, gold)] if gold else None,
            "precision": tp / pred if pred else None,
            "precision_95": [lower_bound(tp, pred), upper_bound(tp, pred)] if pred else None,
        }
    return out


def run(category: str | None, limit: int | None, vision: bool = False, step: int = 1) -> Path:
    labels = [json.loads(x) for x in (DATA / "labels.jsonl").read_text(encoding="utf-8").splitlines()]
    if category:
        labels = [x for x in labels if x["meta"]["doc_category"] == category]
    labels = labels[::step]
    labels = labels[:limit] if limit else labels
    pairs: dict[tuple[str, str], list[tuple[str, str]]] = {}
    confusion: Counter = Counter()
    start = time.perf_counter()
    for label in labels:
        m = label["meta"]
        got = score_page(label, vision)
        pairs.setdefault((m["doc_category"], half(m["original_filename"])), []).extend(got)
        confusion.update(got)
    seconds = time.perf_counter() - start
    result = {
        "source": SOURCE,
        "regions": "vision model (heron ONNX) + geometry" if vision else "geometry only",
        "pages": len(labels),
        "ms_per_page": round(1000 * seconds / max(1, len(labels)), 1),
        "scores": {f"{c} / {h}": metrics(v) for (c, h), v in sorted(pairs.items())},
        "confusion": {f"{g} -> {p}": n for (g, p), n in confusion.most_common()},
    }
    out = OUT / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    (out / "scores.json").write_text(json.dumps(result, indent=1), encoding="utf-8")
    (out / "report.md").write_text(report(result), encoding="utf-8")
    return out


def _pct(x: float | None, bounds: list[float] | None) -> str:
    if x is None or bounds is None:
        return "-"
    return f"{100 * x:.1f}% [{100 * bounds[0]:.0f}-{100 * bounds[1]:.0f}]"


def report(result: dict) -> str:
    lines = [
        "# Layout bench (SC-5.37)",
        "",
        f"Source: {result['source']}. Regions: {result['regions']}. Pages: {result['pages']}.",
        f"Speed: {result['ms_per_page']} ms per page (read + structure). Line-level, 95% bounds in brackets.",
        "",
        "| Set | Class | Lines (gold) | Recall | Precision |",
        "|---|---|---|---|---|",
    ]
    for name, by_class in result["scores"].items():
        for cls, s in by_class.items():
            lines.append(
                f"| {name} | {cls} | {s['gold']} | {_pct(s['recall'], s['recall_95'])} "
                f"| {_pct(s['precision'], s['precision_95'])} |"
            )
    lines += ["", "## Confusion (gold -> predicted, lines)", ""]
    lines += [f"- {k}: {v}" for k, v in result["confusion"].items()]
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("parquet", nargs="+", type=Path)
    r = sub.add_parser("run")
    r.add_argument("--category", choices=CATEGORIES)
    r.add_argument("--limit", type=int)
    r.add_argument("--step", type=int, default=1, help="every n-th page (a spread sample)")
    r.add_argument("--vision", action="store_true", help="regions from the vision model (SC-5.40)")
    args = ap.parse_args()
    if args.cmd == "prepare":
        print(prepare(args.parquet), "pages")
    else:
        if args.vision and not regions.available():
            raise SystemExit("vision model not available: install the layout extra and the weights")
        print(run(args.category, args.limit, args.vision, args.step) / "report.md")


if __name__ == "__main__":
    main()
