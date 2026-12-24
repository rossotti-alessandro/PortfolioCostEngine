"""Train and test the per-figure probability of ``pce.extraction.trust`` on every labelled page (SC-17.24).

    cd backend
    uv run python -m pce.evaluation.trust collect --sets gold,tune,h9 [--shard 0/3]  # read the pages
    uv run python -m pce.evaluation.trust train   --sets gold,tune,h9  # cross-validate, write model
    uv run python -m pce.evaluation.trust test    --sets h10  # score the shipped model

A figure is *right* when a hand-labelled fee has the same size and unit and the label carries at least half
of its words (the protocol's rule), paired one to one, or sitting on the very same spot. Everything else the
app reports as a fee is wrong: a threshold, an invested amount, a return, or a fee under the wrong heading.
Documents, never single figures, are split between training and testing. ``test`` is for pages the model was
not trained on; run it once per fresh set.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle

import numpy as np

from ..extraction import trust
from ..extraction.models import Fact
from .factory import corpus, methods, steps
from .factory.stats import cluster_bootstrap
from .metrics import GoldItem, bbox_hit, fact_value, gold_decimal, label_match, max_pairs, unit_ok

OUT = corpus.ROOT / "var" / "factory" / "trust"
CUTS = (0.5, 0.8, 0.9, 0.95, 0.97)
TREES = {
    "max_iter": 150,
    "learning_rate": 0.06,
    "max_leaf_nodes": 12,
    "min_samples_leaf": 30,
    "l2_regularization": 2,
    "random_state": 0,
}


def _units(name: str) -> list[corpus.Unit]:
    units, skipped = methods.page_set(name)
    print(f"{name}: {len(units)} pages, {len(skipped)} skipped", *skipped[:3], sep="\n  ")
    return units


def collect(sets: list[str], shard: str) -> None:
    k, n = map(int, shard.split("/"))
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sorted(sets, key=lambda s: s not in ("gold", "tune")):  # a fresh set redirects the loader
        for i, u in enumerate(_units(name)):
            path = OUT / f"{u.page_id}.json"
            if i % n != k or path.exists():
                continue
            facts = [f.model_dump(mode="json") for f in steps.locate_production(u, [])]
            gold = [{"value": g.value, "label": g.label, "bbox": g.bbox} for g in u.gold]
            path.write_text(
                json.dumps({"set": name, "page": u.page_id, "doc": u.doc, "facts": facts, "gold": gold})
            )


def judge(gold: list[GoldItem], facts: list[dict]) -> list[str]:
    """Per figure: right | heading (a real fee, label too thin) | value (misread) | not_a_fee."""
    size = lambda v: None if v is None else abs(v)  # noqa: E731
    have = [size(fact_value(f["value"])) for f in facts]
    want = [size(gold_decimal(g.value)) for g in gold]
    fits = [
        [
            i
            for i, f in enumerate(facts)
            if want[k] is not None and have[i] == want[k] and unit_ok(g, f) and label_match(g, f)
        ]
        for k, g in enumerate(gold)
    ]
    paired = set(max_pairs(fits, len(facts)).values())
    out = []
    for i, f in enumerate(facts):
        here = [k for k, g in enumerate(gold) if bbox_hit(g, f)]
        same = [k for k in here if want[k] is not None and want[k] == have[i]]
        if i in paired or any(i in fits[k] for k in same):
            out.append("right")
        else:
            out.append("heading" if same else "value" if here else "not_a_fee")
    return out


def rows(sets: list[str]) -> dict[str, np.ndarray]:
    """One row per fee figure of the stored output: model input, verdict, document, page, app status."""
    x, verdict, doc, page, accepted = [], [], [], [], []
    for path in sorted(OUT.glob("*.json")):
        d = json.loads(path.read_text())
        if d["set"] not in sets:
            continue
        gold = [GoldItem(file=d["page"], page=1, **g) for g in d["gold"]]
        facts = [Fact(**f) for f in d["facts"]]
        verdicts = judge(gold, d["facts"])
        same_page = [f for f in facts if f.kind in trust.KINDS]
        for f, v in zip(facts, verdicts, strict=True):
            if f.kind not in trust.KINDS or f.review is None:
                continue
            x.append(trust.features(f, same_page))
            verdict.append(v)
            doc.append(d["doc"])
            page.append(d["page"])
            accepted.append(f.review.status == "accepted")
    names = {"x": x, "verdict": verdict, "doc": doc, "page": page, "accepted": accepted}
    return {k: np.array(v) for k, v in names.items()}


def _logit(p: np.ndarray) -> np.ndarray:
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def _calibrate(p: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    from sklearn.linear_model import LogisticRegression

    m = LogisticRegression().fit(_logit(p)[:, None], y)
    return float(m.coef_[0][0]), float(m.intercept_[0])


def report(title: str, r: dict[str, np.ndarray], p: np.ndarray) -> None:
    from sklearn.metrics import roc_auc_score

    y = r["verdict"] == "right"
    fee = np.isin(r["verdict"], ("right", "heading"))
    a = r["accepted"]
    print(f"\n{title}: {len(y)} figures, {len(set(r['page']))} pages, {len(set(r['doc']))} documents")
    print(
        f"ranking right above wrong (AUC): app status {roc_auc_score(y, a):.3f}, "
        f"model {roc_auc_score(y, p):.3f}"
    )
    print("| rule | share not checked | right | a real fee, right number | wrong left in |")
    print("|---|---|---|---|---|")
    for name, m in [("app says accepted", a), *((f"p >= {c}", p >= c) for c in CUTS)]:
        if m.any():
            docs = [m & (r["doc"] == d) for d in sorted(set(r["doc"][m]))]
            lo, hi = cluster_bootstrap([(int(y[q].sum()), int(q.sum())) for q in docs])
            right = f"{y[m].mean():.1%} [{lo:.1%}, {hi:.1%}]"
            print(f"| {name} | {m.mean():.1%} | {right} | {fee[m].mean():.1%} | {int((~y[m]).sum())} |")
    print("said / was right, by tenth:", end=" ")
    for c in np.arange(0, 1, 0.1):
        m = (p >= c) & (p < c + 0.1 + (c > 0.85))
        if m.any():
            print(f"{p[m].mean():.2f}/{y[m].mean():.2f} ({m.sum()})", end="  ")
    pages = [m for g in sorted(set(r["page"])) if (m := r["page"] == g).sum() >= 5]
    gap = [abs(p[m].mean() - y[m].mean()) for m in pages]
    print(
        f"\npage accuracy, said vs true: mean gap {np.mean(gap):.1%} over {len(pages)} pages with 5+ figures"
    )


def train(sets: list[str]) -> None:
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.model_selection import GroupKFold

    r = rows(sets)
    y = r["verdict"] == "right"
    raw = np.zeros(len(y))
    for tr, te in GroupKFold(5).split(r["x"], y, r["doc"]):
        raw[te] = (
            HistGradientBoostingClassifier(**TREES).fit(r["x"][tr], y[tr]).predict_proba(r["x"][te])[:, 1]
        )
    p = np.zeros(len(y))
    for tr, te in GroupKFold(5).split(r["x"], y, r["doc"]):  # calibration tested on other documents too
        a, b = _calibrate(raw[tr], y[tr])
        p[te] = 1 / (1 + np.exp(-(a * _logit(raw[te]) + b)))
    report(f"cross-validated on {','.join(sets)}", r, p)
    a, b = _calibrate(raw, y)
    model = {"trees": HistGradientBoostingClassifier(**TREES).fit(r["x"], y), "a": a, "b": b}
    trust.MODEL.write_bytes(data := pickle.dumps(model))
    print(
        f"\nwrote {trust.MODEL} ({len(data) // 1000} kB)\nMODEL_SHA256 = {hashlib.sha256(data).hexdigest()}"
    )


def test(sets: list[str]) -> None:
    r = rows(sets)
    m = trust._model()
    p = 1 / (1 + np.exp(-(m["a"] * _logit(m["trees"].predict_proba(r["x"])[:, 1]) + m["b"])))
    report(f"shipped model on {','.join(sets)}", r, p)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("step", choices=("collect", "train", "test"))
    ap.add_argument("--sets", required=True)
    ap.add_argument("--shard", default="0/1")
    a = ap.parse_args()
    sets = a.sets.split(",")
    {"collect": lambda: collect(sets, a.shard), "train": lambda: train(sets), "test": lambda: test(sets)}[
        a.step
    ]()


if __name__ == "__main__":
    main()
