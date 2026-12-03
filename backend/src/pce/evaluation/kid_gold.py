"""KID cost gold set drafted from each KID's own arithmetic, and the app scored against it (SC-17.2).

A PRIIPs KID prints its costs twice: as rates ("1.93% of the value of your investment per year") and, in
the "composition of costs" table, as amounts on the example investment ("193 USD" on 10,000 USD). The
amounts of the one-year column add up to the "total costs" the KID prints above them. So a KID checks
itself: when entry + exit + ongoing + transaction + performance = total costs, the amounts are read
right, and each amount / investment is an independent gold value for the rate the app extracts.

Gold drafting reads the PDF text layer line by line with its own small rules, never the app's finder or
parsers, so the gold does not inherit the app's mistakes. A KID whose amounts do not add up is not gold
(listed with the reason, for a person to label). Public documents only (Ale, 2026-12-02: Claude may draft
labels on public documents with a 10% spot check by Ale).

``uv run python -m pce.evaluation.kid_gold [--limit N]`` writes ``data/specimens/kid_gold/gold.json``
(labels only, no document text) and ``artifacts/kid-gold/<ts>/report.md``.
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[4]
SPECIMENS = ROOT / "var" / "specimens"
GOLD = ROOT / "data" / "specimens" / "kid_gold" / "gold.json"
OUT = ROOT / "artifacts" / "kid-gold"

CCY = r"(?:EUR|USD|CHF|GBP|JPY|SEK|NOK|DKK|€|\$|£)"
NUM = r"\d{1,3}(?:[ .,'  ]\d{3})*(?:[.,]\d{1,2})?|\d+(?:[.,]\d{1,2})?"
AMOUNT_END = re.compile(rf"(?:{CCY}\s*({NUM})|({NUM})\s*{CCY})\s*$")
AMOUNT_ANY = re.compile(rf"{CCY}\s*({NUM})|({NUM})\s*{CCY}")
PCT = re.compile(r"(\d+(?:[.,]\d+)?)\s*%")

# Row labels of the PRIIPs "composition of costs" table (EN, DE, FR, IT), anchored at the line start.
ROWS = {
    "entry": re.compile(r"^(entry costs|einstiegskosten|co[uû]ts d.entr[ée]e|costi di ingresso)", re.I),
    "exit": re.compile(r"^(exit costs|ausstiegskosten|co[uû]ts de sortie|costi di uscita)", re.I),
    "ongoing": re.compile(
        r"^(management fees|verwaltungsgeb[üu]hren|frais de gestion|commissioni di gestione)", re.I
    ),
    "transaction": re.compile(
        r"^(transaction costs|transaktionskosten|co[uû]ts de transaction|costi di transazione)", re.I
    ),
    "performance": re.compile(
        r"^(performance fees?|erfolgsgeb[üu]hren|commissions? li[ée]es aux r[ée]sultats|"
        r"commissioni di performance|commissions? de performance)",
        re.I,
    ),
}
TOTAL = re.compile(r"^(total costs|kosten insgesamt|gesamtkosten|co[uû]ts totaux|costi totali)", re.I)
INVEST_WORD = re.compile(
    r"invest|anlage|angelegt|placement|placé|esempio|example|beispiel|premium|prämie|premio|prime", re.I
)
NIL = re.compile(r"\b(no|keine?|aucun|nessun[ao]?|non)\b|n/?a\b", re.I)


def dec(s: str) -> Decimal:
    """'10,000' / '10 000' / '1.234,50' / '193' as Decimal (KID amounts: thousands groups, 0-2 decimals)."""
    s = s.replace(" ", " ").replace(" ", " ").replace("'", " ").strip()
    m = re.fullmatch(r"(.*?)([.,])(\d{1,2})", s)  # 1 or 2 digits after the last separator: decimals
    if m:
        whole, frac = m.group(1), m.group(3)
    else:
        whole, frac = s, ""
    whole = re.sub(r"[ .,]", "", whole)
    return Decimal(f"{whole}.{frac}" if frac else whole)


@dataclass
class KidGold:
    file: str
    isin: str | None = None
    invest: Decimal | None = None
    total_1y: Decimal | None = None
    amounts: dict[str, Decimal] = field(default_factory=dict)
    printed_rates: dict[str, Decimal] = field(default_factory=dict)
    status: str = "gold"
    reason: str = ""

    def rate(self, key: str) -> Decimal | None:
        """Gold rate in %: the rate printed on the row, accepted only when its amount agrees with it."""
        return self.printed_rates.get(key)


def _lines(pdf_path: Path) -> list[str]:
    with pdfplumber.open(pdf_path) as pdf:
        out: list[str] = []
        for page in pdf.pages[:4]:
            out += [ln.strip() for ln in (page.extract_text() or "").splitlines() if ln.strip()]
    return out


def _amount(text: str) -> Decimal | None:
    m = AMOUNT_END.search(text)
    if m:
        return dec(m.group(1) or m.group(2))
    return None


def _is_row(text: str) -> bool:
    return bool(TOTAL.search(text) or any(r.search(text) for r in ROWS.values()))


def _row_rate(lines: list[str], i: int) -> Decimal | None:
    """The percentage printed for the row whose label is on line i: on the label line, the line above
    (rate text often sits above a wrapped label), never past another row's label. The amount check in
    ``draft`` rejects a rate taken from the wrong row."""
    for j in (i, i + 1, i + 2):  # the label line, then down to the next row
        if j >= len(lines) or (j != i and _is_row(lines[j])):
            break
        if m := PCT.search(lines[j]):
            return Decimal(m.group(1).replace(",", "."))
    for j in (i - 1, i - 2, i - 3):  # then up, never past the previous row's label
        if j < 0 or _is_row(lines[j]):
            break
        if m := PCT.search(lines[j]):
            return Decimal(m.group(1).replace(",", "."))
    return None


def draft(pdf_path: Path) -> KidGold:
    return draft_lines(pdf_path.name, _lines(pdf_path))


def draft_lines(name: str, lines: list[str]) -> KidGold:
    """Gold for one KID from its text lines; ``status`` says whether the KID's arithmetic accepted it."""
    g = KidGold(file=name)
    m = re.search(r"([A-Z]{2}[A-Z0-9]{9}\d)", name.upper())
    g.isin = m.group(1) if m else None
    for ln in lines:  # the example investment: a round amount with a currency on a line about investing
        if INVEST_WORD.search(ln):
            for m in AMOUNT_ANY.finditer(ln):
                v = dec(m.group(1) or m.group(2))
                if v >= 1000 and v % 1000 == 0:
                    g.invest = v
                    break
        if g.invest:
            break
    for i, ln in enumerate(lines):
        if g.total_1y is None and TOTAL.search(ln):
            am = AMOUNT_ANY.search(ln)
            if am:
                g.total_1y = dec(am.group(1) or am.group(2))
        for key, rx in ROWS.items():
            if key in g.amounts or not rx.search(ln):
                continue
            # the amount sits at the end of the label line, or of one of the next two (wrapped labels)
            for j, cand in enumerate(lines[i : i + 3]):
                if j and (TOTAL.search(cand) or any(r.search(cand) for r in ROWS.values())):
                    break  # the next row starts: this row printed no amount
                a = _amount(cand)
                if a is not None:
                    g.amounts[key] = a
                    break
            if key not in g.amounts and NIL.search(ln):
                g.amounts[key] = Decimal(0)
            if key in ("ongoing", "transaction"):
                r = _row_rate(lines, i)
                if r is not None:
                    g.printed_rates[key] = r
    if not g.invest:
        g.status, g.reason = "not_gold", "no example investment found"
    elif g.total_1y is None:
        g.status, g.reason = "not_gold", "no one-year total costs found"
    elif not {"ongoing", "transaction"} <= g.amounts.keys():
        g.status, g.reason = "not_gold", f"rows found: {sorted(g.amounts)}"
    else:
        for k in ("ongoing", "transaction"):
            r = g.printed_rates.get(k)
            if r is None:
                g.status, g.reason = "not_gold", f"no rate printed for {k}"
                return g
            a = g.amounts[k]
            # the amount is the rate on the investment's value over the year (often the moderate
            # scenario's average), so allow -20% to +15% around the example investment, +-1 unit rounding
            lo, hi = r * g.invest * Decimal("0.8") / 100 - 1, r * g.invest * Decimal("1.15") / 100 + 1
            if not lo <= a <= hi:
                g.status, g.reason = "not_gold", f"{k}: {r}% does not fit {a} on {g.invest}"
                return g
        s = sum(g.amounts.values(), Decimal(0))
        # amounts are rounded to whole units each; allow one unit per row
        if abs(s - g.total_1y) > len(g.amounts):
            g.status, g.reason = "not_gold", f"rows add to {s}, total printed {g.total_1y}"
    return g


# ---------------------------------------------------------------------------------------------- scoring

FEE = {"ongoing": "FUND_ONGOING", "transaction": "FUND_TRANSACTION"}


VARIANTS = ("digital", "scan", "scan_poor", "photo", "photo_hard")


def as_variant(variant: str, pdf: bytes, seed: int) -> bytes:
    """The KID as an office scan, a poor (fax-like) scan or a phone photo, from the realistic benchmark's
    degraders (SC-17.4). The gold stays the printed rate: only the copy the app reads changes."""
    from .realistic import degrade

    if variant == "digital":
        return pdf
    if variant in ("scan", "scan_poor"):
        return degrade.scan(pdf, seed, poor=variant == "scan_poor")
    if variant in ("photo", "photo_hard"):
        return degrade.photo(pdf, seed, hard=variant == "photo_hard")
    raise ValueError(variant)


def app_rates(pdf_path: Path, variant: str = "digital", seed: int = 0) -> dict[str, Decimal]:
    from ..extraction.documents import extract

    res, _ = extract(pdf_path.name, as_variant(variant, pdf_path.read_bytes(), seed))
    out: dict[str, Decimal] = {}
    for f in res.facts:
        if f.kind == "product_cost" and f.value is not None:
            for k, code in FEE.items():
                if f.fee_code == code and k not in out:
                    out[k] = Decimal(str(f.value))
    return out


def judge(gold: KidGold, key: str, app: Decimal | None) -> str:
    """Exact Decimal match with the printed rate (no tolerance, as every other FeeLens scorer)."""
    if app is None:
        return "missed"
    return "correct" if app == gold.rate(key) else "wrong"


def run(limit: int | None, variants: tuple[str, ...] = ("digital",)) -> Path:
    files = sorted(SPECIMENS.glob("kid-*.pdf"))[:limit]
    golds, rows = [], []
    for i, p in enumerate(files):
        g = draft(p)
        golds.append(g)
        if g.status != "gold":
            continue
        for variant in variants:
            app = app_rates(p, variant, seed=i)
            rows += _rows(p.name, g, app, variant)
    if limit is None:  # a partial run must not shrink the committed gold
        _write_gold(golds)
    out = OUT / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    out.mkdir(parents=True, exist_ok=True)
    (out / "rows.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")
    lines = report(golds, rows, len(files))
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[: 3 + 2 * len(variants)]))
    return out


def _rows(name: str, g: KidGold, app: dict[str, Decimal], variant: str) -> list[dict]:
    return [
        {
            "file": name,
            "variant": variant,
            "field": k,
            "gold_rate": str(g.rate(k)),
            "gold_amount": str(g.amounts[k]),
            "invest": str(g.invest),
            "app_rate": None if app.get(k) is None else str(app[k]),
            "outcome": judge(g, k, app.get(k)),
        }
        for k in ("ongoing", "transaction")
    ]


def report(golds: list[KidGold], rows: list[dict], n_files: int) -> list[str]:
    n_gold = sum(g.status == "gold" for g in golds)
    lines = [f"# KID cost gold (SC-17.2), {n_files} KIDs, {n_gold} self-consistent", ""]
    for variant in dict.fromkeys(r["variant"] for r in rows):
        for k in ("ongoing", "transaction"):
            rs = [r for r in rows if r["field"] == k and r["variant"] == variant]
            c = {o: sum(r["outcome"] == o for r in rs) for o in ("correct", "wrong", "missed")}
            lines.append(
                f"- {variant} {k}: {c['correct']}/{len(rs)} correct, {c['wrong']} wrong, {c['missed']} missed"
            )
    lines += ["", "## Not gold", ""] + [f"- {g.file}: {g.reason}" for g in golds if g.status != "gold"]
    lines += ["", "## Errors", ""] + [
        f"- {r['file']} {r['variant']} {r['field']}: app {r['app_rate']}%, gold {r['gold_rate']}%"
        f" ({r['gold_amount']} on {r['invest']})"
        for r in rows
        if r["outcome"] != "correct"
    ]
    return lines


def _write_gold(golds: list[KidGold]) -> None:
    GOLD.parent.mkdir(parents=True, exist_ok=True)
    GOLD.write_text(
        json.dumps(
            [
                {
                    "file": g.file,
                    "isin": g.isin,
                    "status": g.status,
                    "reason": g.reason,
                    "invest": None if g.invest is None else str(g.invest),
                    "total_1y": None if g.total_1y is None else str(g.total_1y),
                    "amounts": {k: str(v) for k, v in g.amounts.items()},
                    "rates": {k: str(v) for k, v in g.printed_rates.items()},
                }
                for g in golds
            ],
            indent=1,
        ),
        encoding="utf-8",
    )


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--variant", default="digital", help=f"comma list of {', '.join(VARIANTS)}")
    args = ap.parse_args()
    print(run(args.limit, tuple(args.variant.split(","))))


if __name__ == "__main__":
    main()
