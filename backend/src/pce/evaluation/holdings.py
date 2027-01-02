"""Score holdings on public sample statement pages against ``data/gold/holdings`` (SC-17.37).

    cd backend
    export PCE_FRESH_PDFS=<folder with one sub-folder per page set>
    uv run python -m pce.evaluation.holdings [--part practice|held_out|h18|h19|...] [--whole]

Each page is read as its own document by the app's own ``extract``; ``--whole`` reads the complete document
and scores its labelled pages, which is what an upload gives: quote that one. A holding is *found* when the
app reads its exact value under a name with at least half of the printed words. ``wrong`` counts holdings
the app reads that the page does not hold: another value, a transaction, a subtotal, or any value for a
holding the page prints without one. Quantity, price and code are scored on the holdings found, and one that
is given but differs from the page counts as ``misread``. The currency is that of the value; the date is
scored once per page.

The pages of a document are either ``practice`` or ``held_out``. Change the reader with the first, then run
the second once per frozen version and look at its totals only. Never run it on client documents.
"""

from __future__ import annotations

import argparse
import json
import os
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from ..extraction.models import DocType, DocumentProfile
from ..extraction.parsers import extract
from .factory import corpus, methods
from .factory.stats import cluster_bootstrap
from .metrics import fact_value, max_pairs, words

GOLD = corpus.ROOT / "data" / "gold" / "holdings"
PARTS = ("practice", "held_out")
FRESH = (
    "h18",
    "h19",
    "h19_funds",
    "h20",
    "h20_funds",
    "h21",
    "h22",
    "h23",
    "h24",
    "h25",
    "h25_accounts",
    "h26",
    "h27",
    "h28",
    "h29",
    "h30",
    "h31",
    "h32",
    "h33",
    "h34",
    "h34_none",
    "h35",
    "h35_none",
    "h36",
    "h36_none",
    "h37",
    "h37_none",
    "h38",
    "h38_none",
    "h39",
    "h39_none",
    "h40",
    "h40_none",
)  # run once per frozen version, so only when asked for by name
FIELDS = ("quantity", "price", "code")


@dataclass
class Holding:
    name: str
    quantity: str = ""
    price: str = ""
    value: str = ""
    code: str = ""
    price_currency: str = ""  # only when it is not the page's
    currency: str = ""  # of the value, only when it is not the page's


@dataclass
class Page:
    page_id: str
    as_of: str | None
    currency: str | None
    total: str | None
    rows: list[Holding] = field(default_factory=list)

    @property
    def set_name(self) -> str:
        return self.page_id.split("-")[0]


def load(parts: tuple[str, ...] = PARTS) -> list[Page]:
    pages: list[Page] = []
    lines = "\n".join((GOLD / f"{part}.txt").read_text(encoding="utf-8") for part in parts)
    for raw in lines.splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        cells = [c.strip() for c in raw.split("  # ")[0].split("|")]
        if raw.startswith("@"):
            pages.append(Page(cells[0][1:], *(None if c == "-" else c for c in cells[1:])))
        else:
            pages[-1].rows.append(Holding(*cells))
    return pages


def _same(a: str | None, b: str | None) -> bool:
    return bool(a and b) and fact_value(a) == Decimal(b)


def _named(row: Holding, fact: dict) -> bool:
    if row.code and row.code in (fact.get("isin"), (fact.get("extra") or {}).get("code"), fact["label"]):
        return True
    want = words(row.name)
    have = words(f"{fact['label']} {fact['evidence'].get('snippet') or ''}")
    return len(want & have) * 2 >= len(want)


def match(rows: list[Holding], facts: list[dict]) -> dict[int, int]:
    """Row index -> index of the app's holding with the same value and name, one to one."""
    fits = [[i for i, f in enumerate(facts) if _same(f["value"], r.value) and _named(r, f)] for r in rows]
    return max_pairs(fits, len(facts))


def score(page: Page, facts: list[dict], profile: dict) -> Counter:
    """Counts for one page. ``facts`` are the app's position facts as JSON."""
    pairs = match(page.rows, facts)
    printed = sum(bool(r.value) for r in page.rows)
    n = Counter(holdings=printed, found=len(pairs), read=len(facts), wrong=len(facts) - len(pairs))
    n["wrong"] -= sum(fact_value(f["value"]) == 0 for f in facts)  # an empty cash account is not an error
    for g, i in pairs.items():
        extra = facts[i].get("extra") or {}
        app = {"quantity": extra.get("quantity"), "price": extra.get("price"), "code": extra.get("code")}
        for name in FIELDS:
            if want := getattr(page.rows[g], name):
                n[f"{name}_gold"] += 1
                right = (
                    want in (app[name], facts[i].get("isin")) if name == "code" else _same(app[name], want)
                )
                n[name] += right
                n["misread"] += bool(app[name]) and not right
        n["currency_gold"] += 1
        currency, right = facts[i].get("currency"), page.rows[g].currency or page.currency
        n["currency"] += currency == right
        n["currency_wrong"] += bool(currency) and currency != right
    if page.as_of:
        n["date_gold"] += 1
        n["date"] += profile.get("as_of") == page.as_of
        n["date_wrong"] += bool(profile.get("as_of")) and profile["as_of"] != page.as_of
    return n


def on_page(facts: list[dict], number: int) -> list[dict]:
    return [f for f in facts if f["evidence"].get("page") == number]


def read(pages: list[Page], whole: bool = False, doc_type: DocType | None = None) -> dict[str, dict]:
    """The app's holdings and document profile per page id; ``whole`` reads the document as an upload."""
    base, out = os.environ.get("PCE_FRESH_PDFS"), {}
    for name in dict.fromkeys(p.set_name for p in pages):
        if base:
            os.environ["PCE_FRESH_PDFS"] = str(Path(base) / name)
        elif whole:
            raise SystemExit("--whole needs PCE_FRESH_PDFS: only it holds the complete documents")
        wanted = {p.page_id for p in pages if p.set_name == name}
        units, _ = methods.page_set(name)
        documents: dict[Path, tuple[list[dict], DocumentProfile]] = {}
        for u in (u for u in units if u.page_id in wanted):
            pdf = next((Path(base) / name).rglob(u.doc)) if base and whole else u.pdf
            if pdf not in documents:
                res, _ = extract(pdf.name, pdf.read_bytes(), doc_type)
                found = [f.model_dump(mode="json") for f in res.facts if f.kind == "position" and f.value]
                documents[pdf] = found, res.profile
            facts, profile = documents[pdf]
            if whole:
                facts = on_page(facts, int(u.page_id.rsplit("-p", 1)[1]))
            out[u.page_id] = {"doc": u.doc, "facts": facts, "profile": profile.model_dump(mode="json")}
    if base:
        os.environ["PCE_FRESH_PDFS"] = base
    return out


def report(pages: list[Page], readings: dict[str, dict]) -> str:
    total, by_doc = Counter(), {}
    lines = ["| Page | Holdings | Found | Wrong | Date |", "|---|---|---|---|---|"]
    for p in pages:
        if p.page_id not in readings:
            lines.append(f"| {p.page_id} | not read: source missing | | | |")
            continue
        r = readings[p.page_id]
        n = score(p, r["facts"], r["profile"])
        total += n
        by_doc.setdefault(r["doc"], Counter()).update(n)
        date = "-" if not n["date_gold"] else "right" if n["date"] else "wrong" if n["date_wrong"] else "none"
        lines.append(f"| {p.page_id} | {n['holdings']} | {n['found']} | {n['wrong']} | {date} |")
    docs = [d for d in by_doc.values() if d["holdings"]]
    if docs:
        lo, hi = cluster_bootstrap([(d["found"], d["holdings"]) for d in docs])
        head = f"Found {total['found']}/{total['holdings']} on {len(docs)} documents [{lo:.1%}, {hi:.1%}]"
        head += f"; wrong {total['wrong']} of {total['read']} read."
        parts = [f"{k} {total[k]}/{total[k + '_gold']}" for k in (*FIELDS, "currency", "date")]
        found = (
            f"Of those found: {', '.join(parts[:-1])}; {total['misread']} quantities, prices or codes "
            f"and {total['currency_wrong']} currencies given but wrong."
        )
        lines = [head, f"{found} Per page: {parts[-1]}.", "", *lines]
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, help="also store the app's readings as JSON (public pages only)")
    ap.add_argument("--part", choices=PARTS + FRESH, help="one part only; default practice and held_out")
    ap.add_argument("--whole", action="store_true", help="read complete documents, as the app does")
    args = ap.parse_args()
    parts = (args.part,) if args.part else PARTS
    # The app leaves out a fund report: those holdings are not the client's. Here the table is the test.
    doc_type = DocType.PORTFOLIO_STATEMENT if (args.part or "").endswith("_funds") else None
    readings = read(load(parts), args.whole, doc_type)
    if args.out:
        args.out.write_text(json.dumps(readings), encoding="utf-8")
    for part in parts:
        text = report(load((part,)), readings)
        print(f"## {part}\n\n{text if part == 'practice' else text.split(chr(10) * 2)[0]}\n")


if __name__ == "__main__":
    main()
