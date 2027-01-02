r"""Train and test the models that propose holdings for a person to check (SC-5.98).

    cd backend
    uv run python -m pce.evaluation.train_rows <folder with <set>/pdf/<document>.pdf> \
        --others <folder of price lists, fund sheets and KIDs> [--write]

Every document is judged by models that never saw another one of its issuer. ``--write`` then trains on all
of them and stores the models; paste the printed hash into ``proposals.MODEL_SHA256``. The sets are named one
by one: ``held_out`` and newer sets stay unseen.
"""

from __future__ import annotations

import argparse
import hashlib
import math
import pickle
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix, vstack
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression

from ..extraction import blocks, columns, lots, proposals, turned
from ..extraction import holdings as h
from ..extraction.layout import PageInfo, read_pdf
from . import holdings as bench

SETS = ("h24", "h25", "h25_accounts", "h26", "h27", "h28", "h29", "h30", "h31", "h32", "h33")
SETS += ("h34", "h34_none", "h35", "h35_none", "h36", "h36_none")
SETS += ("h37", "h37_none", "h38", "h38_none")
NAMES_ONLY = ("practice", "h18", "h19", "h19_funds", "h20", "h20_funds", "h21", "h22", "h23")
OTHERS = (
    "fs-",
    "kid-",
    "ikid-",
    "tariff-",
    "costs-",
    "terms-",
)  # how the names of documents without holdings begin
OTHER_FILES = 90  # of them, spread over all: enough to learn what their tables look like
FOLDS = 12
SEED = 1


@dataclass
class Table:
    part: str
    issuer: str
    page: PageInfo
    guessed: list[columns.Column]
    rows: list[h.Holding]
    right: list[bool]
    others: list[str]  # what stands before the figures on lines that are no holding


@dataclass
class Seen:
    """A page as a whole, and whether it prints holdings."""

    issuer: str
    words: csr_matrix
    held: bool


def _issuer(page_id: str) -> str:
    return re.sub(r"\d", "", page_id.split("-")[2])


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{2,}", text.lower()))


def _others(page: PageInfo, gold: list[bench.Holding]) -> list[str]:
    known = [w for g in gold if (w := _words(g.name))]
    out = []
    for i, line in enumerate(page.lines):
        row = h._row(i, line)
        if not row.numbers:
            continue
        first = min(n.x0 for n in row.numbers)
        name = " ".join(w.text for w in row.words if w.x0 < first)
        words = _words(name)
        if words and len(name) <= 90 and all(len(words & k) < min(len(words), len(k)) / 2 for k in known):
            out.append(name)
    return out


def _tables(job: tuple[Path, dict[int, bench.Page]]) -> tuple[list[Table], list[Seen]]:
    """The labelled pages of one document, read as the app reads them, and every page as a whole: one that
    is not labelled prints no holdings."""
    pdf, labelled = job
    pages = read_pdf(turned.upright(pdf.read_bytes())[0])
    mark = h.decimal_mark(pages)
    out = []
    issuer = _issuer(next(iter(labelled.values())).page_id)
    seen = [
        Seen(issuer, proposals.page_features(p), bool((g := labelled.get(p.number)) and g.rows))
        for p in pages
        if sum(len(ln.text) for ln in p.lines) >= proposals.MIN_LETTERS
    ]
    for page in lots.whole([blocks.joined(replace(p, mark=mark))[0] for p in pages]):
        if (known := labelled.get(page.number)) is None:
            continue
        one, _, guessed, rows = proposals.read_table(page)
        facts = [
            {
                "label": r.name,
                "value": str(r.value),
                "isin": r.isin,
                "extra": {"code": r.code},
                "evidence": {"snippet": one.lines[r.line].text},
            }
            for r in rows
        ]
        good = set(bench.match(known.rows, facts).values())
        right = [i in good for i in range(len(rows))]
        out.append(Table(known.set_name, issuer, one, guessed, rows, right, _others(one, known.rows)))
    return out, seen


def _nothing_held(pdf: Path) -> list[Table]:
    """The tables of a document that holds nothing of a client, all their rows wrong."""
    out = []
    for page in read_pdf(pdf.read_bytes()):
        one, _, guessed, rows = proposals.read_table(blocks.joined(page)[0])
        if rows:
            out.append(Table("others", pdf.stem, one, guessed, rows, [False] * len(rows), []))
    return out


def _names(tables: list[Table]) -> list[tuple[str, str, bool]]:
    """(issuer, name, is a product), each name once per issuer."""
    found = [(_issuer(p.page_id), g.name, True) for p in bench.load((*NAMES_ONLY, *SETS)) for g in p.rows]
    found += [(t.issuer, name, False) for t in tables for name in t.others]
    return list(dict.fromkeys(found))


def _weights(groups: list) -> list[float]:
    """A long list must not decide alone."""
    size = Counter(groups)
    return [1 / math.sqrt(size[g]) for g in groups]


def _fit_names(names: list[tuple[str, str, bool]]) -> LogisticRegression:
    weights = np.array(_weights([(i, y) for i, _, y in names]))
    return LogisticRegression(C=20, class_weight="balanced", max_iter=2000).fit(
        proposals.name_features([n for _, n, _ in names]),
        [y for *_, y in names],
        sample_weight=weights / weights.mean(),
    )


def _fit_rows(tables: list[Table], x: dict[int, np.ndarray]) -> HistGradientBoostingClassifier:
    return HistGradientBoostingClassifier(
        max_iter=100, learning_rate=0.06, max_leaf_nodes=8, class_weight="balanced", random_state=SEED
    ).fit(
        np.vstack([x[id(t)] for t in tables]),
        [y for t in tables for y in t.right],
        sample_weight=_weights([id(t) for t in tables for _ in t.rows]),
    )


def _fit_pages(pages: list[Seen]) -> LogisticRegression:
    return LogisticRegression(C=10, class_weight="balanced", max_iter=3000).fit(
        vstack([p.words for p in pages]), [p.held for p in pages]
    )


def _pdf(folder: Path, part: str, name: str) -> Path:
    """``<set>/pdf/<name>.pdf``; newer sets keep the documents without holdings in a folder of their own."""
    own = folder / part.removesuffix("_none") / "pdf" / part / f"{name}.pdf"
    return own if own.is_file() else folder / part / "pdf" / f"{name}.pdf"


def read(folder: Path, other: Path) -> tuple[list[Table], list[Table], list[Seen]]:
    """The labelled pages, the tables of documents without holdings, and every page as a whole."""
    labelled: dict[Path, dict[int, bench.Page]] = defaultdict(dict)
    for page in bench.load(SETS):
        name, number = re.fullmatch(rf"{page.set_name}-(.+)-p(\d+)", page.page_id).groups()
        labelled[_pdf(folder, page.set_name, name)][int(number)] = page
    pdfs = [f for f in sorted(other.glob("*.pdf")) if f.name.startswith(OTHERS)]
    with ProcessPoolExecutor() as pool:
        found = list(pool.map(_tables, sorted(labelled.items())))
        tables, seen = [t for one, _ in found for t in one], [p for _, one in found for p in one]
        spread = pdfs[:: max(1, len(pdfs) // OTHER_FILES)]
        return tables, [t for one in pool.map(_nothing_held, spread, chunksize=4) for t in one], seen


def learn(
    tables: list[Table], others: list[Table], seen: list[Seen]
) -> tuple[dict, dict[str, int], list[dict]]:
    """The models trained on everything; the fold of each issuer, and the models that never saw a fold. The
    rows are learned with the name scores of a model that did not see their issuer."""
    names, full = _names(tables), [t for t in [*tables, *others] if t.rows]
    issuers = sorted({i for i, *_ in names} | {t.issuer for t in others} | {p.issuer for p in seen})
    fold = {issuer: k % FOLDS for k, issuer in enumerate(issuers)}
    unseen = [{"names": _fit_names([n for n in names if fold[n[0]] != k])} for k in range(FOLDS)]
    x: dict[int, np.ndarray] = {}
    for t in full:
        score = unseen[fold[t.issuer]]["names"].predict_proba
        named = score(proposals.name_features([r.name for r in t.rows]))[:, 1]
        x[id(t)] = proposals.features(t.page, t.guessed, t.rows, named)
    for k, models in enumerate(unseen):
        models["rows"] = _fit_rows([t for t in full if fold[t.issuer] != k], x)
        models["pages"] = _fit_pages([p for p in seen if fold[p.issuer] != k])
    return {"names": _fit_names(names), "rows": _fit_rows(full, x), "pages": _fit_pages(seen)}, fold, unseen


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--others", type=Path, required=True)
    ap.add_argument("--write", action="store_true")
    args = ap.parse_args()
    tables, others, seen = read(args.folder, args.others)
    model, fold, unseen = learn(tables, others, seen)
    told = Counter(
        (p.held, unseen[fold[p.issuer]]["pages"].predict_proba(p.words)[0, 1] >= proposals.NO_LIST)
        for p in seen
    )
    print("pages (holdings, taken for a list):", dict(told))
    counts: dict[str, Counter] = defaultdict(Counter)
    for t in (t for t in [*tables, *others] if t.rows):
        proposals._MODEL = unseen[fold[t.issuer]]
        for y, p in zip(t.right, proposals.chances(t.page, t.guessed, t.rows), strict=True):
            shown = "shown " if p >= proposals.LIKELY else "left out "
            counts[t.part][shown + ("right" if y else "wrong")] += 1
    for part, n in sorted(counts.items()):
        print(part, dict(n))
    print("all", dict(sum(counts.values(), Counter())))
    if args.write:
        proposals.MODEL.write_bytes(data := pickle.dumps(model))
        print(f"{len(data) // 1000} kB\nMODEL_SHA256 = {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
