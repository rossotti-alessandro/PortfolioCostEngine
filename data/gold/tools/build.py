"""Build data/gold/fees.json from the hand-drafted data/gold/fees.txt (SC-17.18).

Same rules and box finder as the ocrbench gold (data/specimens/ocrbench/gt_build.py): each value gets the
box of the text-layer word holding its number, or null when the page has no text layer (image-only
pages) or no word matches. A page block with no lines is a negative page: the right answer is "no fee".

Usage (from the repo root, backend env): ``cd backend && uv run python ../data/gold/tools/build.py``
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "data" / "specimens" / "ocrbench"))
from gt_build import box_items, parse

GOLD = ROOT / "data" / "gold"
FILES = ROOT / "var" / "specimens"


def main() -> None:
    gt = parse((GOLD / "fees.txt").read_text(encoding="utf-8"))
    meta = {
        p["id"]: p
        for p in json.loads((GOLD / "pages.json").read_text(encoding="utf-8"))
    }
    if set(gt) != set(meta):
        sys.exit(f"pages.json and fees.txt disagree: {sorted(set(gt) ^ set(meta))}")
    boxed = total = 0
    for pid, items in gt.items():
        p = meta[pid]
        total += len(items)
        if not p["text_layer"]:
            for it in items:
                it["bbox"] = None
            continue
        with pdfplumber.open(FILES / p["file"]) as pdf:
            words = (
                pdf.pages[p["page"] - 1].dedupe_chars().extract_words()
            )  # fake-bold pages print each char twice
        boxed += box_items(pid, items, words)
    out = {
        "about": "Held-out gold fee figures (SC-17.18), drafted by Claude on public documents, a random 10% "
        "checked by Ale. bbox: PDF points, top-left origin, from the text layer; null when there is no "
        "trustworthy text layer. Empty items = negative page. Rules: fees.txt header.",
        "pages": {pid: {"items": items} for pid, items in gt.items()},
    }
    (GOLD / "fees.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(gt)} pages, {total} fee figures, {boxed} with a box")


if __name__ == "__main__":
    main()
