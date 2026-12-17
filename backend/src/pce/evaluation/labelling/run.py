"""Labelling lab (SC-17.20): which way of reading a number's context best says what kind of number it is?

A method is three choices, applied to every printed number on a page (``context.candidates``):

    decider    is it a fee figure?            rules | vocabulary | linear | knn | embedding | local model |
                                               combinations (or, and, vote, cascade)
    composer   what is it called?              which context pieces make its label (row, headers, section,
                                               group/product row, label-column title, ...)
    unit       rate or amount?                 own unit | + header unit (app rule) | + any header/group unit

Scored with the factory scorer (``factory.score.score_unit``, best pairing) on the gold pages (SC-17.18),
dev half to pick, held-out half to report, plus a STRICT label check that a long label cannot game: half of
the gold label's words in the label AND a third of the label's words in the gold label (snippet ignored).
Learned deciders never see the page they score (dev out-of-fold by document, held-out trained on dev +
ocrbench).

    cd backend && uv run python -m pce.evaluation.labelling [--embed] [--judge <scores.json>]
"""

from __future__ import annotations

import argparse
import functools
import hashlib
import json
import multiprocessing
import pickle
import subprocess
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime

import numpy as np

from ...extraction import finder
from ...extraction.models import Evidence, Fact, Review
from ...extraction.vocab import map_fee_label
from .. import metrics
from ..factory import corpus
from ..factory import score as fscore
from ..factory.stats import cluster_bootstrap, mcnemar_exact, wilson
from ..factory.steps import read
from ..realistic.universe import ROOT
from . import judge, learn
from .context import Candidate, candidates

OUT = ROOT / "var" / "labelling"

# Thousands of methods re-score the same labels: memoise the scorer's word splitter (pure function).
metrics.words = functools.lru_cache(maxsize=None)(metrics.words)

# context pieces a decider reads (and a composer names the figure with)
CTX: dict[str, tuple[str, ...]] = {
    "own": ("own",),
    "row": ("own", "row"),
    "row+hdr": ("own", "row", "hdr"),
    "row+hdrs": ("own", "row", "hdrs"),
    "finder": ("heading", "own", "row", "hdr"),
    "row+hdrs+head": ("heading", "own", "row", "hdrs"),
    "row+hdrs+head+group": ("heading", "group", "own", "row", "hdrs"),
    "row+hdrs+head+group+labcol": ("heading", "group", "labcol", "own", "row", "hdrs"),
    "near": ("heading", "group", "labcol", "own", "row", "right", "hdrs"),
    "near+title": ("title", "heading", "group", "labcol", "own", "row", "right", "hdrs"),
    "row+hband": ("own", "row", "hband"),
    "band": ("heading", "hleft", "own", "row", "hband"),
    "band+group": ("heading", "group", "hleft", "own", "row", "hband"),
    "lineleft+band": ("heading", "group", "hleft", "lineleft", "hband"),
    "near2": ("heading", "group", "labcol", "hleft", "own", "row", "right", "hband", "hdrs"),
    "window": ("heading", "above", "line"),
    "line+hdrs": ("heading", "line", "hdrs"),
    "all": (
        "title",
        "heading",
        "group",
        "labcol",
        "hleft",
        "above",
        "own",
        "row",
        "lineleft",
        "right",
        "line",
        "hdr",
        "hdrs",
        "hband",
    ),
}
COMPOSERS = (
    "row",
    "row+hdr",
    "row+hdrs",
    "finder",
    "row+hdrs+head",
    "row+hdrs+head+group",
    "row+hdrs+head+group+labcol",
    "near",
    "near+title",
    "line+hdrs",
    "row+hband",
    "band",
    "band+group",
    "lineleft+band",
    "near2",
)
UNITS = ("own", "header", "any-header")


# ---------- data ----------


def load(corpus_name: str) -> list[tuple[corpus.Unit, list[Candidate]]]:
    units, _ = corpus.load(("digital",), None, corpus_name)
    out = []
    for u in units:
        pages, _ = read(u, "text")
        out.append((u, candidates(pages, u.gold)))
    return out


def dataset() -> dict:
    path = OUT / "cands.pkl"
    if path.exists():
        return pickle.loads(path.read_bytes())  # noqa: S301  (our own cache file)
    OUT.mkdir(parents=True, exist_ok=True)
    data = {"gold": load("gold"), "ocrbench": load("ocrbench")}
    path.write_bytes(pickle.dumps(data))
    return data


# ---------- deciders: one score in [0, 1] per candidate ----------

_PCT_ANY = finder.PERCENT_HEADER


def value_gate(c: Candidate) -> bool:
    return c.accepted or (c.weak and bool(finder.AMOUNT_HEADER.search(c.ctx["hdr"] + " " + c.ctx["hdrs"])))


def vetoed(c: Candidate) -> bool:
    lab = f"{c.ctx['own']} {c.ctx['row']}"
    return bool(
        finder.NOT_FEE.search(lab)
        or (
            not finder.FEE_WORDS.search(lab)
            and (finder.NOT_FEE.search(c.ctx["hdr"]) or finder.SCENARIO.search(c.ctx["heading"]))
        )
        or finder.ISIN_CODE.search(lab)
    )


def rule_score(parts: tuple[str, ...], vocab: bool = False) -> Callable[[Candidate], float]:
    def f(c: Candidate) -> float:
        text = c.text(parts)
        hit = map_fee_label(text) is not None if vocab else bool(finder.FEE_WORDS.search(text))
        return float(hit and value_gate(c) and not vetoed(c))

    return f


def _folds(units: list[corpus.Unit], k: int = 5) -> list[int]:
    return [hashlib.sha256(u.doc.encode()).digest()[1] % k for u in units]


def learned_scores(data: dict, build: Callable, make_model: Callable) -> dict[str, np.ndarray]:
    """Out-of-fold scores on gold dev, trained-on-dev+ocrbench scores on gold held-out, per unit key."""
    gold = data["gold"]
    bench = [c for _, cs in data["ocrbench"] for c in cs]
    dev = [(u, cs) for u, cs in gold if u.split == "dev"]
    held = [(u, cs) for u, cs in gold if u.split == "heldout"]
    out: dict[str, np.ndarray] = {}

    def y(cs):
        return np.array([c.gold is not None for c in cs], dtype=float)

    folds = _folds([u for u, _ in dev])
    for k in sorted(set(folds)):
        train = bench + [c for (u, cs), f in zip(dev, folds, strict=True) if f != k for c in cs]
        test = [(u, cs) for (u, cs), f in zip(dev, folds, strict=True) if f == k]
        model, enc = build_and_fit(build, make_model, train, y(train))
        for u, cs in test:
            out[u.key] = model.predict(enc(cs)) if cs else np.zeros(0)
    train = bench + [c for _, cs in dev for c in cs]
    model, enc = build_and_fit(build, make_model, train, y(train))
    for u, cs in held:
        out[u.key] = model.predict(enc(cs)) if cs else np.zeros(0)
    return out


def build_and_fit(build, make_model, train, ytr):
    x, enc = build(train)
    return make_model().fit(x, ytr), enc


def linear_builder(parts, chars=True, flags=True):
    def build(train):
        def enc(cs):
            return learn.matrix(cs, parts, chars=chars, flags=flags)

        return enc(train), enc

    return build


def knn_builder(parts):
    def build(train):
        x, idf = learn.char_matrix([c.text(parts) for c in train])

        def enc(cs):
            return learn.char_matrix([c.text(parts) for c in cs], idf)[0]

        return x, enc

    return build


def embed_builder(cache: dict[int, np.ndarray], with_shape: bool):
    """Vectors precomputed per candidate (id -> vector); optionally joined with the number's shape."""

    def vec(cs):
        v = np.vstack([cache[id(c)] for c in cs])
        if not with_shape:
            return v
        sh = learn.matrix(cs, (), chars=False, flags=False)[:, :]
        cols = np.unique(sh.indices)
        return np.hstack([v, sh[:, cols].toarray()]), cols

    def build(train):
        if not with_shape:
            return vec(train), lambda cs: vec(cs)
        x, cols = vec(train)

        def enc(cs):
            v = np.vstack([cache[id(c)] for c in cs])
            sh = learn.matrix(cs, (), chars=False, flags=False)
            return np.hstack([v, sh[:, cols].toarray()])

        return x, enc

    return build


# ---------- turning scores into facts ----------


def unit_of(c: Candidate, mode: str) -> str:
    n = c.num
    if n.unit or mode == "own":
        return n.unit
    hdr = finder._header_unit(n, f"{c.ctx['own']} {c.ctx['row']}", c.ctx["hdr"])
    if hdr or mode == "header":
        return hdr
    if n.currency or abs(n.value) > 100:
        return ""
    for t in (c.ctx["hdrs"], c.ctx["group"], c.ctx["labcol"], c.ctx["right"]):
        if _PCT_ANY.search(t) and not finder.CURRENCY_HEADER.search(t):
            return "%"
    return ""


def label_of(c: Candidate, composer: str) -> str:
    parts = [c.ctx[p] for p in CTX[composer] if c.ctx.get(p)]
    seen, out = set(), []
    for p in parts:
        if p not in seen:
            seen.add(p)
            out.append(p)
    return " › ".join(out)


def facts_for(
    cs: list[Candidate], scores: np.ndarray, thr: float, accept: float, composer: str, unit: str
) -> list[Fact]:
    out = []
    for c, s in zip(cs, scores, strict=True):
        if s < thr:
            continue
        u = unit_of(c, unit)
        out.append(
            Fact(
                key=f"{c.page}:{c.bbox[0]}:{c.bbox[1]}",
                kind="fee_mention",
                field="rate_pct" if u == "%" else ("rate_bp" if u == "bp" else "amount"),
                label=label_of(c, composer)[:300],
                value=str(c.num.value),
                currency=c.num.currency,
                fee_code=None,
                review=Review(status="accepted" if s >= accept else "needs_review"),
                evidence=Evidence(page=c.page, bbox=[round(x, 2) for x in c.bbox], snippet=c.line_text[:300]),
            )
        )
    return out


def strict_match(gold: metrics.GoldItem, fact: dict) -> bool:
    want = metrics.words(gold.label)
    have = metrics.words(fact.get("label", ""))
    both = len(want & have)
    return bool(want) and both * 2 >= len(want) and both * 3 >= max(len(have), 1)


def score_both(gold, facts, pages) -> dict:
    official = fscore.score_unit(gold, facts, pages)
    orig = fscore.label_match
    fscore.label_match = strict_match
    try:
        strict = fscore.score_unit(gold, facts, pages)
    finally:
        fscore.label_match = orig
    official["strict"] = strict["correct"]
    official["strict_hits"] = strict["hits"]
    official["strict_wrong_accepted"] = strict["accepted_wrong"]
    return official


# ---------- the grid ----------


def deciders(data: dict, embed: bool, judges: dict[str, dict[str, list[float]]]) -> dict[str, dict]:
    """name -> {"kind": "binary"|"prob", "scores": {unit key: array}}."""
    gold = data["gold"]
    out: dict[str, dict] = {}
    for name in (
        "own",
        "row",
        "row+hdr",
        "finder",
        "row+hdrs+head+group+labcol",
        "near",
        "band+group",
        "near2",
        "window",
        "all",
    ):
        for vocab in (False, True):
            f = rule_score(CTX[name], vocab)
            out[f"{'vocab' if vocab else 'rules'}[{name}]"] = {
                "kind": "binary",
                "scores": {u.key: np.array([f(c) for c in cs]) for u, cs in gold},
            }
    t0 = time.time()
    for name in ("row+hdr", "finder", "near", "near2", "all"):
        for chars, flags in ((True, True), (False, True), (True, False)):
            tag = f"linear[{name}{'' if chars else ',nochar'}{'' if flags else ',noflag'}]"
            out[tag] = {
                "kind": "prob",
                "scores": learned_scores(
                    data, linear_builder(CTX[name], chars, flags), lambda: learn.Linear(1.0)
                ),
            }
            print(f"  {tag} {time.time() - t0:.0f}s", flush=True)
    for name in ("row+hdr", "finder", "near", "near2"):
        for k in (5, 15):
            tag = f"knn{k}[{name}]"
            out[tag] = {
                "kind": "prob",
                "scores": learned_scores(data, knn_builder(CTX[name]), lambda k=k: learn.Knn(k)),
            }
            print(f"  {tag} {time.time() - t0:.0f}s", flush=True)
    if embed:
        emb = learn.Embedder()
        for name in ("finder", "near2"):
            allc = [c for part in data.values() for _, cs in part for c in cs]
            vecs = emb.encode([c.text(CTX[name]) or "(none)" for c in allc])
            cache = {id(c): v for c, v in zip(allc, vecs, strict=True)}
            for with_shape in (False, True):
                tag = f"embed-linear[{name}{',shape' if with_shape else ''}]"
                out[tag] = {
                    "kind": "prob",
                    "scores": learned_scores(
                        data, embed_builder(cache, with_shape), lambda: learn.Linear(1.0)
                    ),
                }
            out[f"embed-knn[{name}]"] = {
                "kind": "prob",
                "scores": learned_scores(data, embed_builder(cache, False), lambda: learn.Knn(15)),
            }
            print(f"  embed {name} {time.time() - t0:.0f}s", flush=True)
    judged: dict[str, dict[str, np.ndarray]] = {}
    for jname, per_unit in judges.items():
        # a number the judge did not see counts as "not a fee" when the judge decides alone
        out[jname] = {"kind": "prob", "scores": {k: np.clip(np.array(v), 0, 1) for k, v in per_unit.items()}}
        judged[jname] = {k: np.array(v) for k, v in per_unit.items()}
    # combinations
    base_rule = out["rules[finder]"]["scores"]
    lin = out["linear[near2]"]["scores"]
    knn = out["knn15[near2]"]["scores"]
    combos = {
        "rules[finder] OR linear[near2]>=.8": lambda k: np.maximum(
            base_rule[k], (lin[k] >= 0.8).astype(float)
        ),
        "rules[finder] AND linear[near2]>=.2": lambda k: base_rule[k] * (lin[k] >= 0.2),
        "mean(linear,knn)[near2]": lambda k: (lin[k] + knn[k]) / 2,
        "vote(rules,linear,knn)": lambda k: ((base_rule[k] + (lin[k] >= 0.5) + (knn[k] >= 0.5)) >= 2).astype(
            float
        ),
        "cascade rules->linear (linear decides only rules' no)": lambda k: np.where(
            base_rule[k] > 0, np.maximum(lin[k], 0.9), lin[k]
        ),
    }
    if "linear[all]" in out:
        la = out["linear[all]"]["scores"]
        combos["mean(linear[near2],linear[all])"] = lambda k: (lin[k] + la[k]) / 2
    if "embed-linear[near2,shape]" in out:
        el = out["embed-linear[near2,shape]"]["scores"]
        combos["mean(linear,embed)[near2]"] = lambda k: (lin[k] + el[k]) / 2
        combos["mean(linear,knn,embed)[near2]"] = lambda k: (lin[k] + knn[k] + el[k]) / 3
    for jname in judges:
        js = judged[jname]
        combos[f"linear[near2] then {jname} on 0.2-0.8"] = lambda k, js=js: np.where(
            (lin[k] > 0.2) & (lin[k] < 0.8) & (js[k] >= 0), js[k], lin[k]
        )
    for name, fn in combos.items():
        out[name] = {"kind": "prob", "scores": {u.key: fn(u.key) for u, _ in gold}}
    return out


_JOB: dict = {}


def _eval_one(job: tuple[str, float, str, str]) -> list[dict]:
    dname, thr, comp, unit = job
    d = _JOB["decs"][dname]
    accept = 0.5 if d["kind"] == "binary" else 0.9
    name = f"{dname} | t={thr} | label={comp} | unit={unit}"
    rows = []
    for u, cs in _JOB["gold"]:
        facts = facts_for(cs, d["scores"][u.key], thr, accept, comp, unit)
        r = score_both(u.gold, facts, _JOB["pages"][u.key])
        rows.append(
            {
                "method": name,
                "decider": dname,
                "unit_key": u.key,
                "doc": u.doc,
                "family": u.family,
                "split": u.split,
                **r,
            }
        )
    return rows


def evaluate(
    data: dict, decs: dict[str, dict], composers=COMPOSERS, units=UNITS, workers: int = 3
) -> list[dict]:
    """Every decider x threshold x composer x unit rule on every gold page, in parallel processes."""
    gold = data["gold"]
    _JOB.update(decs=decs, gold=gold, pages={u.key: read(u, "text")[0] for u, _ in gold})
    jobs = [
        (dname, thr, comp, unit)
        for dname, d in decs.items()
        for thr in ((0.5,) if d["kind"] == "binary" else (0.3, 0.5, 0.7))
        for comp in composers
        for unit in units
    ]
    print(f"  {len(jobs)} methods to score", flush=True)
    with multiprocessing.get_context("fork").Pool(workers) as pool:
        parts = pool.map(_eval_one, jobs, chunksize=8)
    return [r for p in parts for r in p]


def references(data: dict) -> list[dict]:
    """The finder (geometry, no checker) and the app's whole extract(), scored the same way."""
    from ..factory.steps import locate_production

    rows = []
    for u, _ in data["gold"]:
        pages = read(u, "text")[0]
        for name, facts in (
            ("REF finder", finder.find_fees(pages)),
            ("REF app (production extract)", locate_production(u, pages)),
        ):
            for f in facts:
                if f.review is None:
                    f.review = Review(status="accepted")
            r = score_both(u.gold, facts, pages)
            rows.append(
                {
                    "method": name,
                    "decider": name,
                    "unit_key": u.key,
                    "doc": u.doc,
                    "family": u.family,
                    "split": u.split,
                    **r,
                }
            )
    return rows


def summarise(rows: list[dict]) -> dict[str, dict]:
    by: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        by[(r["method"], r["split"])].append(r)
    out: dict[str, dict] = defaultdict(dict)
    for (m, split), rs in by.items():
        g = sum(r["gold"] for r in rs)
        pred = sum(r["predicted"] for r in rs)
        acc = sum(r["accepted"] for r in rs)
        corr, strict = sum(r["correct"] for r in rs), sum(r["strict"] for r in rs)
        wrong = sum(r["accepted_wrong"] for r in rs)
        accc = sum(r["accepted_correct"] for r in rs)
        prec = strict / pred if pred else 0.0
        rec = strict / g if g else 0.0
        out[m][split] = {
            "gold": g,
            "found": corr,
            "strict": strict,
            "predicted": pred,
            "accepted": acc,
            "automatic": accc,
            "wrong_accepted": wrong,
            "found_pct": corr / g if g else 0.0,
            "strict_pct": rec,
            "precision": prec,
            "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
            "wrong_accepted_pct": wrong / max(wrong + accc, 1),
        }
    return out


def report(rows: list[dict], summ: dict, meta: dict) -> str:
    def pct(x):
        return f"{100 * x:.1f}%"

    methods = [m for m in summ if "dev" in summ[m] and "heldout" in summ[m]]
    best_f1 = sorted(methods, key=lambda m: -summ[m]["dev"]["f1"])[:25]
    best_found = sorted(methods, key=lambda m: -summ[m]["dev"]["strict_pct"])[:10]
    refs = [m for m in methods if m.startswith("REF")]
    by_doc = defaultdict(lambda: defaultdict(lambda: [0, 0, ""]))  # method -> doc -> [strict, gold]
    hits = defaultdict(dict)
    for r in rows:
        if r["split"] == "heldout":
            d = by_doc[r["method"]][r["doc"]]
            d[0] += r["strict"]
            d[1] += r["gold"]
            hits[r["method"]][r["unit_key"]] = r["strict_hits"]
    L = [
        "# Labelling lab (SC-17.20) — LAB results",
        "",
        f"Run {meta['date']}, commit `{meta['commit']}`, {meta['methods']} methods, gold pages digital "
        f"({meta['pages']} pages, dev picks, held-out reports). Strict = label shares words both ways with "
        "the gold label (no snippet). Precision = strict-paired facts / emitted facts. Brackets: 95% "
        "document bootstrap. Wrong accepted: Wilson.",
        "",
        "## Top 25 on dev by strict F1, with held-out",
        "",
        "| Method | dev F1 | dev strict found | held-out strict found [95%] | held-out found (official) | "
        "held-out precision | held-out wrong accepted | vs finder (held-out, strict) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    ref_hits = hits.get("REF finder", {})

    def line(m):
        d, h = summ[m]["dev"], summ[m]["heldout"]
        ci = cluster_bootstrap([(v[0], v[1]) for v in by_doc[m].values()])
        w = wilson(h["wrong_accepted"], h["wrong_accepted"] + h["automatic"])
        a = b = 0
        for k, s in hits[m].items():
            r0 = ref_hits.get(k, "")
            for x, y in zip(r0, s, strict=False):
                a += x == "1" and y == "0"
                b += x == "0" and y == "1"
        p = mcnemar_exact(b, a)
        ci_s = f"[{pct(ci[0])}–{pct(ci[1])}]" if ci else ""
        w_s = f"{pct(h['wrong_accepted_pct'])} [{pct(w[0])}–{pct(w[1])}]" if w else "–"
        return (
            f"| {m} | {d['f1']:.3f} | {pct(d['strict_pct'])} | {pct(h['strict_pct'])} {ci_s} | "
            f"{pct(h['found_pct'])} | {pct(h['precision'])} | {w_s} | +{b} / −{a} (p={p:.3g}) |"
        )

    L += [line(m) for m in best_f1]
    L += ["", "## Top 10 on dev by strict found (recall), with held-out", "", L[6], L[7]]
    L += [line(m) for m in best_found]
    L += ["", "## References", "", L[6], L[7]]
    L += [line(m) for m in refs]
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--embed", action="store_true", help="add the multilingual sentence-embedding deciders")
    ap.add_argument(
        "--judge",
        action="append",
        default=[],
        help="stored local-model judge runs (folder names under var/labelling/judge)",
    )
    ap.add_argument("--quick", action="store_true", help="few composers/units (smoke run)")
    ap.add_argument("--workers", type=int, default=3)
    args = ap.parse_args(argv)
    t0 = time.time()
    data = dataset()
    print(f"candidates: {sum(len(cs) for _, cs in data['gold'])} gold-page numbers", flush=True)
    judges = {}
    for name in args.judge:  # folders under var/labelling/judge, e.g. q35-4b-number
        judges[name] = judge.scores(name, data["gold"])
    decs = deciders(data, args.embed, judges)
    (OUT / "deciders.pkl").write_bytes(pickle.dumps(decs))  # for error analysis without re-training
    comps = ("finder", "near") if args.quick else COMPOSERS
    units = ("header",) if args.quick else UNITS
    rows = evaluate(data, decs, comps, units, args.workers) + references(data)
    summ = summarise(rows)
    commit = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"],  # noqa: S607  (lab tool, git on PATH)
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    ).stdout.strip()
    meta = {
        "date": datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC"),
        "commit": commit,
        "methods": len(summ),
        "pages": len(data["gold"]),
        "minutes": round((time.time() - t0) / 60, 1),
    }
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = ROOT / "artifacts" / "labelling" / stamp
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "summary.json").write_text(json.dumps({"meta": meta, "summary": summ}, default=str))
    (folder / "rows.json").write_text(json.dumps(rows, default=str))
    (folder / "report.md").write_text(report(rows, summ, meta), encoding="utf-8")
    print(f"{meta['methods']} methods in {meta['minutes']} min -> {folder / 'report.md'}")
    return 0
