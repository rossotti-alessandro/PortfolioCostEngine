"""Train and test the model that says which column of a holdings table is which (SC-5.86).

    cd backend
    export PCE_FRESH_PDFS=<folder with one sub-folder per page set>
    uv run python -m pce.evaluation.train_columns --others <folder of price lists and cost sheets> [--write]

Every page is judged by a model that never saw another page of its issuer. The report counts the holdings
the shown rows give (proven by their own figures), and those a person gets by confirming the guess
unchanged. ``--write`` then trains on all pages and stores the model; paste the printed hash into
``columnmodel.MODEL_SHA256``. The sets are named one by one: ``held_out`` and newer sets stay unseen.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import pickle
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestClassifier

from ..extraction import columnmodel, columns
from ..extraction import holdings as h
from ..extraction.layout import PageInfo, read_pdf
from . import holdings as bench
from .factory import methods

SETS = (
    "practice",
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
)
CLIENT = ("h20", "h21", "h22", "h23", "h24", "h25", "h26")
OTHER_PAGES = 350  # pages of price lists and cost sheets, where no column is one of holdings
FOLDS = 12
SEED = 1


@dataclass
class Table:
    part: str
    issuer: str
    gold: list[bench.Holding]
    page: PageInfo
    x: np.ndarray | None  # features per column; None when the page shows no table
    roles: list[str]


def forest() -> RandomForestClassifier:
    return RandomForestClassifier(
        100, class_weight="balanced_subsample", min_samples_leaf=4, n_jobs=-1, random_state=SEED
    )


def _cells(page: PageInfo) -> tuple[list[columns.Column], list[int], list[list[str]]]:
    cols = columns.find_columns(page)
    rows = columns._table(page) if cols else []
    return cols, [i for i, _ in rows], [[columns._text(ws, cols, c) for c in cols] for _, ws in rows]


def _roles(page: PageInfo, cols: list[columns.Column], gold: list[bench.Holding]) -> list[str]:
    """The role of each column: the field of the labelled holdings that most of its cells print."""
    mark = h._decimal_mark([h._row(i, ln) for i, ln in enumerate(page.lines)])
    texts = [[columns._text(h._words(ln), cols, c) for c in cols] for ln in page.lines]
    amounts = [[h.readings(t, mark) if h._NUMBER.match(t) else [] for t in r] for r in texts]
    votes: Counter[tuple[str, int]] = Counter()
    for g in (g for g in gold if g.value):
        at = [i for i, r in enumerate(amounts) if any(Decimal(g.value) in a for a in r)]
        for i in at[:3]:
            for j, text in enumerate(texts[i]):
                for role in columns.FIGURES:
                    votes[role, j] += bool(w := getattr(g, role)) and Decimal(w) in amounts[i][j]
                votes["code", j] += bool(g.code) and g.code in text
                same = set(re.findall(r"\w{2,}", text.lower())) & set(re.findall(r"\w{2,}", g.name.lower()))
                if text != g.code or text == g.name:
                    votes["name", j] += len(same) + (text == g.name)
    out = ["ignore"] * len(cols)
    for (role, j), n in votes.most_common():
        if n and role not in out and out[j] == "ignore":
            out[j] = role
    return out


def _table(part: str, issuer: str, gold: list[bench.Holding], page: PageInfo) -> Table:
    if split := columns.side_by_side(page):
        page = split[0]
    cols, lines, cells = _cells(page)
    if not cols:
        return Table(part, issuer, gold, page, None, [])
    x = columnmodel.features(page, cols, lines, cells)[0]
    return Table(part, issuer, gold, page, x, _roles(page, cols, gold))


def _labelled() -> Iterator[Table]:
    base = Path(os.environ["PCE_FRESH_PDFS"])
    for part in SETS:
        pages = bench.load((part,))
        for name in dict.fromkeys(p.set_name for p in pages):
            os.environ["PCE_FRESH_PDFS"] = str(base / name)
            units = {u.page_id: u for u in methods.page_set(name)[0]}
            for p in (p for p in pages if p.set_name == name and p.page_id in units):
                issuer = p.page_id.split("-")[2]
                page = read_pdf(units[p.page_id].pdf.read_bytes())[0]
                yield _table(part, issuer, p.rows, page)
    os.environ["PCE_FRESH_PDFS"] = str(base)


def _features(pdf: Path) -> list[np.ndarray]:
    return [t.x for page in read_pdf(pdf.read_bytes()) if (t := _table("", "", [], page)).x is not None]


def _others(folder: Path) -> list[np.ndarray]:
    """Tables of documents that hold no holdings."""
    pdfs = [p for p in sorted(folder.rglob("*.pdf")) if not p.name.startswith(("statement", "fund"))]
    with ProcessPoolExecutor() as pool:
        found = [x for xs in pool.map(_features, pdfs) for x in xs]
    return found[:: max(1, len(found) // OTHER_PAGES)]


def _fit(tables: list[Table], others: list[np.ndarray]) -> RandomForestClassifier:
    known = [t for t in tables if t.x is not None]
    x = np.vstack([*(t.x for t in known), *others])
    y = [r for t in known for r in t.roles] + ["ignore"] * sum(map(len, others))
    return forest().fit(x, y)


def _as_fact(r: h.Holding) -> dict:
    return {
        "label": r.name,
        "value": str(r.value),
        "isin": r.isin,
        "extra": {"code": r.code},
        "evidence": {"snippet": r.name},
    }


def _count(t: Table) -> Counter:
    shown = columns.learned_rows(t.page)
    guess = columns.guess_columns(t.page)
    after = columns.with_columns(t.page, shown, guess) if any(c.role == "value" for c in guess) else shown
    n = Counter(pages=1, holdings=sum(bool(r.value) for r in t.gold))
    for key, rows in (("shown", shown), ("confirmed", after)):
        n[key] = len(bench.match(t.gold, [_as_fact(r) for r in rows]))
        n[f"{key} wrong"] = len(rows) - n[key]
    return n


def test(tables: list[Table], others: list[np.ndarray]) -> dict[str, Counter]:
    """Counts per set, each page read by a model that saw no page of its issuer."""
    issuers = sorted({t.issuer for t in tables})
    out: dict[str, Counter] = defaultdict(Counter)
    for k in range(FOLDS):
        unseen = set(issuers[k::FOLDS])
        columnmodel._MODEL = _fit([t for t in tables if t.issuer not in unseen], others)
        for t in (t for t in tables if t.issuer in unseen):
            out[t.part] += _count(t)
    columnmodel._MODEL = None
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--others", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    tables, others = list(_labelled()), _others(args.others)
    counts = test(tables, others)
    for part, n in counts.items():
        print(part, dict(n))
    print("all", dict(sum(counts.values(), Counter())))
    print("client reports", dict(sum((counts[p] for p in CLIENT), Counter())))
    if args.write:
        model = _fit(tables, others).set_params(n_jobs=1)
        columnmodel.MODEL.write_bytes(data := pickle.dumps(model))
        print(f"{len(data) // 1000} kB\nMODEL_SHA256 = {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
