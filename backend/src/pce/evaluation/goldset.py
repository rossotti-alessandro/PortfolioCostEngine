"""One registry over every gold layer, so each benchmark and the QA judge read the same truth (SC-17.18).

Layers (all on disk in git; third-party PDFs themselves are fetched into var/, never committed):

- ``ocrbench``: 54 public fee pages, 813 figures. The parsers were tuned on them: a regression floor.
- ``gold_pages``: 77 public fee pages from documents no parser was tuned on (``data/gold``), every family.
- ``kid_gold``: public KIDs whose own cost table closes (``data/specimens/kid_gold``), self-consistent.
- ``statements``: holdings and account totals of real public sample statements.
- ``synthetic``: SYNTHETIC statements, ex-post cost reports and trade advices; gold = generator input.

``coverage()`` is the family x condition matrix; ``sample()`` the seeded 10% of drafted labels Ale checks;
``load(file)`` the expected values for one document (None when no gold exists: the caller falls back).

``uv run python -m pce.evaluation.goldset [--sample out.json]`` prints the coverage table.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import tempfile
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from .factory.corpus import CONDITIONS
from .realistic import documents, generate
from .realistic.universe import ROOT

OCRBENCH = ROOT / "data" / "specimens" / "ocrbench"
GOLD = ROOT / "data" / "gold"
KID_GOLD = ROOT / "data" / "specimens" / "kid_gold" / "gold.json"
STATEMENTS = (ROOT / "data" / "specimens" / "statements" / "gold.json", GOLD / "statements.json")
# Every family a FeeLens analyst uploads. Synthetic statements use generate.LAYOUTS, 18 per run.
FAMILIES = (
    "statement", "ex_post_report", "trade_advice", "mandate_contract", "tariff_ch", "tariff_it",
    "tariff_eu", "cost_disclosure", "fund_kid", "sp_kid", "sp_termsheet", "insurance", "fund_report",
)  # fmt: skip
SYNTHETIC_STATEMENTS = 18
# Conditions each layer is scored in today: fee pages in the factory (five), KIDs in kid_gold --variant
# (five), synthetic documents in pce.evaluation.realistic (all five plus sideways/annotated).
LAYER_CONDITIONS = {
    "ocrbench": CONDITIONS,
    "gold_pages": CONDITIONS,
    "kid_gold": CONDITIONS,
    "statements": ("digital",),
    "synthetic": CONDITIONS,
}
# ocrbench document_type -> family; price lists split by the manifest's jurisdiction (_family)
OCRBENCH_FAMILY = {
    "kid_priips": "fund_kid", "kid_finsa": "sp_kid", "portfolio_statement": "statement",
    "annual_cost_report": "ex_post_report", "insurance_kid": "insurance", "insurance_dip": "insurance",
    "factsheet": "fund_report", "annual_report_fund": "fund_report", "prospectus": "fund_report",
}  # fmt: skip
MANIFEST = ROOT / "data" / "reference" / "specimen_corpus.csv"


@cache
def _jurisdiction() -> dict[str, str]:
    with MANIFEST.open(encoding="utf-8") as f:
        return {r["file"]: r["jurisdiction"] for r in csv.DictReader(f)}


def _family(page: dict) -> str:
    if page.get("family"):
        return page["family"]
    kind = page["document_type"]
    if kind in ("general_price_list", "custody_tariff"):
        return {"CH": "tariff_ch", "IT": "tariff_it"}.get(_jurisdiction().get(page["file"], ""), "tariff_eu")
    return OCRBENCH_FAMILY.get(kind, kind)


@dataclass
class FeeGold:
    label: str
    value: str
    page: int
    fee_code: str | None = None
    isin: str | None = None
    unit: str | None = None  # amount | pct, when the layer knows it


@dataclass
class DocumentGold:
    """What a correct reading of one document gives. ``None`` fields are not labelled, not zero."""

    file: str
    layer: str
    family: str
    synthetic: bool
    currency: str | None = None
    holdings_count: int | None = None
    holdings_total: str | None = None
    fees: list[FeeGold] = field(default_factory=list)


def _json(path: Path) -> dict | list:
    return json.loads(path.read_text(encoding="utf-8"))


def _fee_pages(layer: str) -> list[DocumentGold]:
    if layer == "gold_pages":
        pages, gold = _json(GOLD / "pages.json"), _json(GOLD / "fees.json")["pages"]
    else:
        pages = [p for p in _json(OCRBENCH / "pages.json") if p["variant"] == "original"]
        gold = _json(OCRBENCH / "groundtruth.json")["pages"]
    out: dict[str, DocumentGold] = {}
    for p in pages:
        if p["id"] not in gold:
            continue
        doc = out.setdefault(p["file"], DocumentGold(p["file"], layer, _family(p), synthetic=False))
        doc.fees += [FeeGold(it["label"], it["value"], p["page"]) for it in gold[p["id"]]["items"]]
    return list(out.values())


def _kids() -> list[DocumentGold]:
    out = []
    for k in _json(KID_GOLD):
        if k["status"] != "gold":
            continue
        fees = [
            FeeGold(f"{name} on {k['invest']}", v, 0, f"KID_{name.upper()}", k["isin"], "amount")
            for name, v in k["amounts"].items()
        ]
        fees += [
            FeeGold(f"{name} rate", v, 0, f"KID_{name.upper()}", k["isin"], "pct")
            for name, v in k["rates"].items()
        ]
        out.append(DocumentGold(k["file"], "kid_gold", "fund_kid", synthetic=False, fees=fees))
    return out


def _statements() -> list[DocumentGold]:
    out = []
    for path in STATEMENTS:
        for file, s in _json(path).items():
            if file.startswith("_"):
                continue
            n = len(s["positions"]) if s.get("positions") else None
            fees = [FeeGold(f["label"], f["value"], f["page"]) for f in s.get("fees", [])]
            out.append(
                DocumentGold(
                    file, "statements", "statement", False, s["currency"], n, s["holdings_total"], fees
                )
            )
    return out


@cache
def _synthetic() -> tuple[DocumentGold, ...]:
    """Regenerated each time (seeded, about 2 s): the gold is the generator's input, never stale."""
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        for g in generate.build(Path(tmp) / "s", SYNTHETIC_STATEMENTS):
            fees = [FeeGold(f["label"], f["value"], f["page"], f["code"], unit="amount") for f in g.fees]
            n = len(g.positions)
            out.append(DocumentGold(g.file, "synthetic", "statement", True, g.currency, n, g.total, fees))
        for d in documents.build(Path(tmp) / "d"):
            fees = [FeeGold(f["label"], f["value"], f["page"], f["fee_code"], unit=f["unit"]) for f in d.fees]
            out.append(DocumentGold(d.file, "synthetic", d.family, True, d.currency, fees=fees))
    return tuple(out)


def documents_gold(synthetic: bool = True) -> list[DocumentGold]:
    """Every labelled document of every layer."""
    docs = _fee_pages("ocrbench") + _fee_pages("gold_pages") + _kids() + _statements()
    return docs + list(_synthetic()) if synthetic else docs


def load(file_name: str) -> DocumentGold | None:
    """Expected values for one document by file name (the QA judge's hook); a later layer adds fees."""
    hits = [d for d in documents_gold() if d.file == Path(file_name).name]
    if not hits:
        return None
    doc = hits[0]
    for other in hits[1:]:
        doc.fees += other.fees
        doc.holdings_total = doc.holdings_total or other.holdings_total
        doc.holdings_count = doc.holdings_count or other.holdings_count
        doc.currency = doc.currency or other.currency
    return doc


def coverage(docs: list[DocumentGold] | None = None) -> dict[str, dict[str, int]]:
    """Labelled figures per family and condition (0 = a gap). Holdings totals count as one figure."""
    table = {fam: dict.fromkeys(CONDITIONS, 0) for fam in FAMILIES}
    for d in docs if docs is not None else documents_gold():
        n = len(d.fees) + (d.holdings_total is not None)
        for cond in LAYER_CONDITIONS[d.layer]:
            table.setdefault(d.family, dict.fromkeys(CONDITIONS, 0))[cond] += n
    return table


def sample(share: float = 0.10, seed: int = 1712) -> list[dict]:
    """The seeded random share of Claude-drafted labels (gold pages and new statements) for Ale to check."""
    pages = {p["id"]: p for p in _json(GOLD / "pages.json")}
    items = [
        {"source": "gold_pages", "page_id": pid, "file": pages[pid]["file"], "page": pages[pid]["page"], **it}
        for pid, g in _json(GOLD / "fees.json")["pages"].items()
        for it in g["items"]
    ]
    items += [
        {"source": "statements", "file": f, "page": s["accounts"][0]["page"], "label": "holdings total",
         "value": s["holdings_total"]}
        for f, s in _json(GOLD / "statements.json").items()
        if not f.startswith("_")
    ]  # fmt: skip
    rng = random.Random(seed)  # noqa: S311  (reproducible sample, not cryptography)
    picked = rng.sample(items, max(1, round(len(items) * share)))
    return [{k: v for k, v in it.items() if k not in ("bbox", "in_table")} for it in picked]


def _table(cov: dict[str, dict[str, int]]) -> str:
    head = "| family | " + " | ".join(CONDITIONS) + " |\n|---|" + "---:|" * len(CONDITIONS)
    rows = [f"| {fam} | " + " | ".join(str(c[k]) for k in CONDITIONS) + " |" for fam, c in cov.items()]
    return "\n".join([head, *rows])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--sample", type=Path, help="write the 10%% spot-check sample to this JSON file")
    args = ap.parse_args(argv)
    docs = documents_gold()
    by_layer: dict[str, list[int]] = {}
    for d in docs:
        by_layer.setdefault(d.layer, [0, 0])
        by_layer[d.layer][0] += 1
        by_layer[d.layer][1] += len(d.fees) + (d.holdings_total is not None)
    for layer, (n_docs, n_figs) in by_layer.items():
        print(f"{layer}: {n_docs} documents, {n_figs} figures")
    print(_table(coverage(docs)))
    if args.sample:
        args.sample.write_text(json.dumps(sample(), indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"sample -> {args.sample}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
