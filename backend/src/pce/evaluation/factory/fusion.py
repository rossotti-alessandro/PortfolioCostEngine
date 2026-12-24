"""Learned combiners for the method factory: fusion of several readers' figures, weighted votes, routers.

Every reader proposes figures; figures that sit at the same spot with the same number form a *cluster*.
A combiner decides, per cluster, whether to report it, which reader's label to keep and whether a person
must confirm it. The learned combiners are trained on one frozen page set (``--train``, default h4) and
then scored on other sets, so a set is never used both to fit and to judge a combiner.

    cd backend && uv run python -m pce.evaluation.factory.fusion --train h4

Inspired by 2026 work on calibrated straight-through processing (a shallow gradient-boosted model over
agreement, layout and value features, with a Learn-then-Test threshold for the auto-accept error budget)
and on VLM ensembles (plain majority vote with a medoid tie-break beats confidence weighting). Lab only:
needs scikit-learn, which is not an app dependency.
"""

from __future__ import annotations

import argparse
import math
import pickle
import sys
from collections import defaultdict

from ...extraction.models import Fact
from ..metrics import _page_ok, fact_value, label_match, unit_ok

try:  # the gold parser that reads U+2018 thousands marks (SC-17.20); main's plain parser otherwise
    from ..metrics import gold_decimal
except ImportError:
    from ..metrics import to_decimal as gold_decimal
from . import corpus
from .score import fact_dict

READERS = ("app-table", "app", "linker", "grid", "finder", "finder-layout")
FAMILIES = ("tariff", "costs", "kid", "insurance", "mandate", "statement", "expost", "other")
MODEL = corpus.ROOT / "var" / "factory" / "fusion" / "model.pkl"
INCLUDE = 0.2  # report a cluster when its best label is at least this likely right (missing costs more)
ALPHA = 0.03  # error budget for auto-accepted figures (Learn-then-Test, fixed-sequence)


class NoModel(Exception):
    """The combiner was not trained, or scikit-learn is missing."""


def family(name: str) -> str:
    for key, fam in (
        ("tariff", "tariff"),
        ("cost", "costs"),
        ("kid", "kid"),
        ("insur", "insurance"),
        ("mandate", "mandate"),
        ("statement", "statement"),
        ("expost", "expost"),
        ("ex_post", "expost"),
    ):
        if key in name:
            return fam
    return "other"


def _words(s: str | None) -> set[str]:
    return {w for w in "".join(c.lower() if c.isalnum() else " " for c in s or "").split() if len(w) > 2}


def _jac(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a and b else 0.0


def _ok(f: Fact) -> bool:
    return f.review is None or f.review.status != "needs_review"


def clusters(got: dict[str, list[Fact]], same) -> list[list[tuple[str, Fact]]]:
    """Group every reader's figures: same number at the same spot (``same`` is methods._same)."""
    out: list[list[tuple[str, Fact]]] = []
    for name in READERS:
        for f in got.get(name, []):
            home = next((c for c in out if any(same(f, g) for _, g in c)), None)
            if home is None:
                out.append([(name, f)])
            else:
                home.append((name, f))
    return out


def correct(unit: corpus.Unit, f: Fact) -> bool:
    """Does this one figure match a gold figure (value, unit, page and label)? Used to train only."""
    d = fact_dict(f)
    v = fact_value(d.get("value"))
    if v is None:
        return False
    for g in unit.gold:
        want = gold_decimal(g.value) if g.value is not None else None
        if want is None or abs(want) != abs(v):
            continue
        if _page_ok(g, d) and unit_ok(g, d) and label_match(g, d):
            return True
    return False


def features(unit: corpus.Unit, got: dict[str, list[Fact]], c: list[tuple[str, Fact]], i: int) -> list[float]:
    name, f = c[i]
    backers = {n for n, _ in c}
    mine = _words(f.label)
    others = [_words(g.label) for j, (_, g) in enumerate(c) if j != i]
    v = fact_value(str(f.value)) if f.value is not None else None
    app = got.get("app", [])
    return [
        *(float(name == r) for r in READERS),
        *(float(r in backers) for r in READERS),
        float(len(backers)),
        float(sum(_ok(g) for _, g in c)),
        float(_ok(f)),
        float(len(mine)),
        sum(_jac(mine, o) for o in others) / len(others) if others else 0.0,
        float(sum(_jac(mine, o) >= 0.5 for o in others)),
        math.log10(float(abs(v)) + 1) if v is not None else -1.0,
        float("pct" in (f.field or "")),
        *(float(family(unit.family) == fam) for fam in FAMILIES),
        sum(not _ok(g) for g in app) / max(len(app), 1),
        float(len(app)),
    ]


def _fingerprint(unit: corpus.Unit, pages) -> list[float]:
    """Where the words and numbers sit on the page: a 12 x 12 grid of line boxes, plus number density."""
    grid = [0.0] * 144
    nums = 0
    total = 0
    for p in pages:
        for line in p.lines:
            for cell in line.cells:
                x = min(11, max(0, int(12 * (cell.bbox[0] + cell.bbox[2]) / 2 / max(p.width, 1))))
                y = min(11, max(0, int(12 * (cell.bbox[1] + cell.bbox[3]) / 2 / max(p.height, 1))))
                grid[12 * y + x] += 1
                total += 1
                nums += any(ch.isdigit() for ch in cell.text)
    norm = math.sqrt(sum(g * g for g in grid)) or 1.0
    return [g / norm for g in grid] + [nums / max(total, 1)]


# ---------------------------------------------------------------- training


def train(set_name: str) -> dict:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.model_selection import GroupKFold

    from . import methods

    units, _ = methods.page_set(set_name)
    X, y, groups, found = [], [], [], {}
    hits = defaultdict(lambda: [0, 0])  # (reader, family) -> [right figures, all figures]
    prints = []
    for u in units:
        got = {}
        for r in READERS:
            d = methods._load(set_name, r, u)
            if d is None:
                raise SystemExit(f"{r} has no stored output for {u.page_id}: run it on {set_name} first")
            got[r] = d["facts"]
        rows = {r: methods.score_unit(u.gold, got[r], methods._text_pages(u)) for r in READERS}
        found[u.page_id] = {r: rows[r]["correct"] / max(rows[r]["gold"], 1) for r in READERS}
        prints.append((_fingerprint(u, methods._text_pages(u)), u.page_id))
        for r in READERS:
            for f in got[r]:
                ok = correct(u, f)
                for key in ((r, family(u.family)), (r, "*")):
                    hits[key][0] += ok
                    hits[key][1] += 1
        for c in clusters(got, methods._same):
            for i in range(len(c)):
                X.append(features(u, got, c, i))
                y.append(int(correct(u, c[i][1])))
                groups.append(u.doc)
    # out-of-fold probabilities (folds by document) pick the auto-accept threshold honestly
    oof = [0.0] * len(y)
    model = lambda: HistGradientBoostingClassifier(max_leaf_nodes=15, max_iter=200, learning_rate=0.05)  # noqa: E731
    for fit, held in GroupKFold(n_splits=5).split(X, y, groups):
        m = model().fit([X[i] for i in fit], [y[i] for i in fit])
        for i, p in zip(held, m.predict_proba([X[i] for i in held])[:, 1], strict=True):
            oof[i] = float(p)
    accept = ltt_threshold(oof, y)
    weights = {k: (h[0] + 1) / (h[1] + 2) for k, h in hits.items()}
    by_family: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for u in units:
        for r in READERS:
            by_family[family(u.family)][r].append(found[u.page_id][r])
    route = {
        fam: max(READERS, key=lambda r, fam=fam: sum(by_family[fam][r]) / len(by_family[fam][r]))
        for fam in by_family
    }
    bundle = {
        "trained_on": set_name,
        "model": model().fit(X, y),
        "accept": accept,
        "weights": weights,
        "route": route,
        "knn": [(fp, found[pid]) for fp, pid in prints],
        "figures": len(y),
    }
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    MODEL.write_bytes(pickle.dumps(bundle))
    return bundle


def ltt_threshold(p: list[float], y: list[int], alpha: float = ALPHA) -> float:
    """Lowest threshold whose accepted figures stay under ``alpha`` wrong with 95% confidence, testing
    thresholds from strict to loose and stopping at the first failure (fixed-sequence Learn-then-Test)."""
    from scipy.stats import beta

    best = 1.01
    for t in [x / 100 for x in range(99, 4, -1)]:
        n = sum(pi >= t for pi in p)
        if n == 0:
            continue
        wrong = sum(pi >= t and not yi for pi, yi in zip(p, y, strict=True))
        upper = beta.ppf(0.95, wrong + 1, n - wrong)  # Clopper-Pearson upper bound
        if upper > alpha:
            break
        best = t
    return best


# ---------------------------------------------------------------- combiners (methods.Method.combine)

_bundle: dict | None = None


def bundle() -> dict:
    global _bundle
    if _bundle is None:
        if not MODEL.exists():
            raise NoModel(f"no trained combiner at {MODEL}: run fusion --train first")
        try:
            _bundle = pickle.loads(MODEL.read_bytes())  # noqa: S301 - written by train() on this machine
        except ModuleNotFoundError as e:
            raise NoModel(f"needs {e.name}") from e
    return _bundle


def _pick(c: list[tuple[str, Fact]], score, status: str, reason: str | None) -> Fact:
    from .methods import _copy

    best = max(range(len(c)), key=score)
    return _copy(c[best][1], status, reason)


def medoid_vote(unit: corpus.Unit, got: dict[str, list[Fact]]):
    """Two or more readers agree; the label most like the others' labels wins (sure readers count double)."""
    from .methods import _same

    out = []
    for c in clusters(got, _same):
        backers = {n for n, _ in c}
        if len(backers) < 2:
            continue
        labels = [_words(f.label) for _, f in c]

        def central(i: int, c=c, labels=labels) -> float:
            return sum((1 + _ok(c[j][1])) * _jac(labels[i], labels[j]) for j in range(len(c)) if j != i)

        sure = len(backers) >= 3 and sum(_ok(f) for _, f in c) >= 2
        out.append(_pick(c, central, "accepted" if sure else "needs_review", None if sure else "split_vote"))
    return out, READERS


def weighted_vote(unit: corpus.Unit, got: dict[str, list[Fact]]):
    """Each reader's vote weighs what its figures were worth on the training set for this family."""
    from .methods import _same

    w = bundle()["weights"]
    fam = family(unit.family)

    def weight(name: str) -> float:
        return w.get((name, fam), w.get((name, "*"), 0.5))

    out = []
    for c in clusters(got, _same):
        miss = 1.0
        for n in {n for n, _ in c}:
            miss *= 1 - weight(n)
        if 1 - miss < 0.5:
            continue
        sure = 1 - miss >= 0.9
        out.append(_pick(c, lambda i, c=c: weight(c[i][0]), "accepted" if sure else "needs_review", None))
    return out, READERS


def fused(gated: bool):
    """The learned model scores every candidate label; the best one is kept if likely enough. ``gated``:
    auto-accept only above the Learn-then-Test threshold; otherwise above one half."""

    def run(unit: corpus.Unit, got: dict[str, list[Fact]]):
        from .methods import _same

        b = bundle()
        out = []
        for c in clusters(got, _same):
            p = b["model"].predict_proba([features(unit, got, c, i) for i in range(len(c))])[:, 1]
            best = max(range(len(c)), key=lambda i, p=p: p[i])
            if p[best] < INCLUDE:
                continue
            sure = p[best] >= (b["accept"] if gated else 0.5)
            out.append(_pick(c, lambda i, p=p: p[i], "accepted" if sure else "needs_review", None))
        return out, READERS

    return run


def learned_route(unit: corpus.Unit, got: dict[str, list[Fact]]):
    """The reader that found most on the training set's pages of the same family."""
    from .methods import _copy

    pick = bundle()["route"].get(family(unit.family), "app-table")
    return [_copy(f) for f in got[pick]], (pick,)


def knn_route(unit: corpus.Unit, got: dict[str, list[Fact]]):
    """The reader that did best on the three training pages whose word layout looks most like this one."""
    from .methods import _copy, _text_pages

    fp = _fingerprint(unit, _text_pages(unit))
    near = sorted(bundle()["knn"], key=lambda k: -sum(a * b for a, b in zip(fp, k[0], strict=True)))[:3]
    pick = max(READERS, key=lambda r: sum(f[r] for _, f in near))
    return [_copy(f) for f in got[pick]], (pick,)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--train", default="h4", help="frozen page set to fit on (never one you score)")
    a = ap.parse_args(argv)
    b = train(a.train)
    print(
        f"trained on {a.train}: {b['figures']} candidate labels, auto-accept at p >= {b['accept']:.2f}, "
        f"routes {b['route']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
