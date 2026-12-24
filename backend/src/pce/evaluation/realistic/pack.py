"""A full SYNTHETIC prospect pack for the end-to-end browser run (SC-16.3).

``uv run python -m pce.evaluation.realistic.pack <out_dir>``

Two banks of one fictitious family: a Ticino bank statement photographed with a phone (Italian) and a
Lugano private bank statement as a born-digital PDF (English), plus the issuers' real public KIDs for every
fund and ETF they hold (specimen corpus, ``var/specimens``). Every statement page says SYNTHETIC; the KIDs
are public documents. The app's own ``extract()`` and ``analyse()`` run on the folder, so the browser run
can assert that the dashboard shows exactly what the engine computes, and ``expected.json`` adds the
hand-checked figures (printed fees, KID ongoing charges) the result must match.
"""

from __future__ import annotations

import argparse
import json
import shutil
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

from ...analysis import analyse
from ...demo.offline import load_folder
from ...demo.spec import PROPOSAL_DEFAULTS
from .e2e import build_prospect, expected_product_cost
from .generate import PERIOD

BANKS = (("ch_ticino_it", "photo", 4242), ("ch_private_en", "digital", 5151))


def full_year(printed: Decimal) -> Decimal:
    """Printed fees scaled to 365 days, worked out here and not by the engine it checks."""
    start, end = (date(*map(int, reversed(d.split(".")))) for d in PERIOD)
    return (printed * 365 / ((end - start).days + 1)).quantize(Decimal("0.01"))


def build(out: Path) -> dict:
    docs = out / "documents"
    if docs.exists():
        shutil.rmtree(docs)
    docs.mkdir(parents=True)
    expected: dict = {"banks": [], "fees_printed": "0", "fund_ocf": "0"}
    fees, ocf = Decimal(0), Decimal(0)
    for layout, condition, seed in BANKS:
        work = out / f"work-{layout}"
        built = build_prospect(work, layout, condition, seed)
        for f in (work / "documents").iterdir():
            name = f.name if f.name.startswith("kid_") else f"{layout}-{f.name}"
            shutil.copy(f, docs / name)  # a KID held at both banks is one file: uploaded once
        bank_fees = sum((Decimal(x["value"]) for x in built["gold"]["fees"]), Decimal(0))
        fees += bank_fees
        ocf += expected_product_cost(built["kids"])
        expected["banks"].append(
            {
                "layout": layout,
                "condition": condition,
                "bank": built["gold"].get("bank"),
                "total_assets": built["gold"]["total"],
                "positions": len(built["gold"]["positions"]),
                "kids": len(built["kids"]),
                "fees_printed": str(bank_fees),
            }
        )
    expected["fees_printed"] = str(fees)
    expected["fee_period"] = list(PERIOD)
    expected["fees_full_year"] = str(full_year(fees))
    expected["fund_ocf"] = str(ocf.quantize(Decimal("0.01")))
    t0 = time.perf_counter()
    documents, facts = load_folder(docs)
    t1 = time.perf_counter()
    result = analyse({"domicile": "CH"}, documents, facts, PROPOSAL_DEFAULTS)
    expected["read_seconds"] = round(t1 - t0, 1)
    expected["analysis_seconds"] = round(time.perf_counter() - t1, 2)
    cur = result["current"]
    expected["engine"] = {
        k: cur.get(k)
        for k in ("total_known", "billed_known", "embedded_known", "total_bps", "scope_aum", "is_complete")
    }
    if abs(Decimal(cur["billed_known"]) - full_year(fees)) > Decimal("0.10"):  # cents rounded per line
        raise ValueError(f"engine bills {cur['billed_known']}, full-year fees are {full_year(fees)}")
    expected["files"] = sorted(p.name for p in docs.iterdir())
    (out / "analysis.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    (out / "expected.json").write_text(json.dumps(expected, indent=1, default=str), encoding="utf-8")
    return expected


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    print(json.dumps(build(ap.parse_args().out), indent=1, default=str))


if __name__ == "__main__":
    main()
