"""Benchmark units: every hand-checked fee page, in every condition a client's copy arrives in.

Two page sets: ``ocrbench`` (54 pages the parsers were tuned on: a regression floor, split dev/held-out by
document) and ``gold`` (data/gold, SC-17.18: 77 pages from documents no parser was tuned on, every
document family). ``--corpus all`` runs both. Both are split dev/held-out by document the same way, so
winners are picked on dev documents; on the gold pages, both halves are unseen by the parsers.

A unit is (page, condition). The page is cut from its public source PDF only when the source still has
the SHA-256 recorded in ``pages.json``: publishers replace KIDs and price lists in place, and a changed
document would be scored against figures it no longer prints. Such pages are listed as skipped, never
scored. Conditions are made with the realistic benchmark's degraders (SC-9.8), seeded per page, so every
run sees the same pixels. Files land in ``var/factory/pages`` (git-ignored: third-party pages).
"""

from __future__ import annotations

import hashlib
import io
import json
from dataclasses import dataclass, field
from pathlib import Path

import pypdfium2

from ...extraction import layout
from ..metrics import GoldItem
from ..realistic import degrade
from ..realistic.universe import ROOT

BENCH = ROOT / "data" / "specimens" / "ocrbench"
GOLD = ROOT / "data" / "gold"
CORPORA = ("ocrbench", "gold", "tune", "all")
SOURCES = (ROOT / "var" / "specimens", Path("/mnt/project-files/corpus/documents"))
CACHE = ROOT / "var" / "factory" / "pages"
CONDITIONS = ("digital", "scan", "photo", "scan_poor", "photo_hard")
IMAGE_ONLY = {"scan", "photo", "scan_poor", "photo_hard"}  # no text layer: only OCR can read them


@dataclass
class Unit:
    page_id: str
    doc: str  # source file: the cluster for statistics and the dev/held-out split
    family: str  # document type of the source (kid_priips, custody_tariff, ...)
    language: str
    condition: str
    pdf: Path
    gold: list[GoldItem] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.page_id}@{self.condition}"

    @property
    def split(self) -> str:
        """Fixed by the document name, so every page of a document falls on the same side."""
        return "heldout" if hashlib.sha256(self.doc.encode()).digest()[0] % 2 else "dev"


def _source(file: str, sha: str) -> bytes | None:
    for base in SOURCES:
        for path in [base / file, *base.glob(f"**/{file}")] if base.exists() else []:
            if path.is_file():
                data = path.read_bytes()
                if hashlib.sha256(data).hexdigest() == sha:
                    return data
    return None


def _one_page(data: bytes, page: int) -> bytes:
    src, one = layout.open_pdfium(data), pypdfium2.PdfDocument.new()
    if src.get_formtype():
        # A copied page loses the document's form, and with it the filled-in values in every picture of
        # the page; drawing them into the page content first keeps what the reader of the PDF sees.
        src[page - 1].flatten()
    one.import_pages(src, [page - 1])
    buf = io.BytesIO()
    one.save(buf)
    return buf.getvalue()


def _make(digital: bytes, condition: str, seed: int) -> bytes:
    if condition == "digital":
        return digital
    if condition in ("scan", "scan_poor"):
        return degrade.scan(digital, seed, poor=condition == "scan_poor")
    return degrade.photo(digital, seed, hard=condition == "photo_hard")


def gold_items(page_id: str, items: list[dict], condition: str) -> list[GoldItem]:
    """Boxes only on the digital copy: a photo moves every figure, so a box check would be meaningless."""
    return [
        GoldItem(
            file=page_id,
            value=it["value"],
            label=it["label"],
            page=1,
            bbox=it.get("bbox") if condition == "digital" else None,
        )
        for it in items
    ]


def _pages(name: str) -> tuple[list[dict], dict]:
    if name in ("gold", "tune"):
        folder = GOLD if name == "gold" else GOLD / "tune"
        pages = json.loads((folder / "pages.json").read_text())
        return pages, json.loads((folder / "fees.json").read_text())["pages"]
    pages = [p for p in json.loads((BENCH / "pages.json").read_text()) if p["variant"] == "original"]
    return pages, json.loads((BENCH / "groundtruth.json").read_text())["pages"]


def load(
    conditions: tuple[str, ...] = CONDITIONS, limit: int | None = None, name: str = "ocrbench"
) -> tuple[list[Unit], list[str]]:
    """Units for every page of the named page set and condition, plus the reasons pages were skipped."""
    pages, gold = [], {}
    for one in ("ocrbench", "gold") if name == "all" else (name,):
        p, g = _pages(one)
        pages += p[:limit]
        gold |= g
    units, skipped = [], []
    for p in pages:
        if p["id"] not in gold:
            skipped.append(f"{p['id']}: no gold")
            continue
        folder = CACHE / p["id"]
        digital_path = folder / "digital.pdf"
        if not digital_path.exists():
            data = _source(p["file"], p["sha256"])
            if data is None:
                skipped.append(f"{p['id']}: source missing or changed since labelling ({p['file']})")
                continue
            folder.mkdir(parents=True, exist_ok=True)
            digital_path.write_bytes(_one_page(data, p["page"]))
        seed = int(hashlib.sha256(p["id"].encode()).hexdigest()[:8], 16)
        for cond in conditions:
            path = folder / f"{cond}.pdf"
            if not path.exists():
                path.write_bytes(_make(digital_path.read_bytes(), cond, seed))
            units.append(
                Unit(
                    page_id=p["id"],
                    doc=p["file"],
                    family=p.get("family") or p["document_type"],
                    language=p["language"],
                    condition=cond,
                    pdf=path,
                    gold=gold_items(p["id"], gold[p["id"]]["items"], cond),
                )
            )
    return units, skipped
