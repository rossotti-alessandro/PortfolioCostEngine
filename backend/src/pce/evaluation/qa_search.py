"""How often "Ask the documents" finds the right printed line, for any search method (SC-21.4).

Question set: ``data/gold/qa`` (public documents in eight packs, each pack asked like one client's folder).
A method is ``app`` (what the app answers, refusals included; ``PCE_SEARCH_MODELS=off`` for its keyword
search) or ``<search>[+<reranker>]``: search is ``bm25`` (keywords), ``bm25t`` (with document titles), an
embedding model folder, or ``bm25t|<model>`` (both lists fused by rank); models are folders under
``var/models``. Questions, documents and models stay on this machine.

    uv run python -m pce.evaluation.qa_search bm25 e5-small "bm25|e5-small+rr-mmarco"

Measures: ``@1``/``@5`` = a line that answers is the first / among the five shown; ``near`` = one of the five
is within two printed lines of it; ``pool`` = it is among the candidates the reranker sees; ``AUC`` = how well
the top score separates answerable from unanswerable questions. Intervals resample documents. dev packs
choose, held-out packs are quoted.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np

from ..extraction import layout
from ..retrieval import answer, hybrid, semantic
from ..retrieval.index import Index, Passage, passages
from .factory.corpus import _source
from .factory.stats import cluster_bootstrap
from .realistic.universe import ROOT

GOLD = ROOT / "data" / "gold" / "qa"
CACHE = ROOT / "var" / "qa"
MODELS = ROOT / "var" / "models"
DEV = {"P1", "P3", "P5", "P7"}
KEYWORD = {"bm25", "bm25t"}  # bm25t: the document title counts as context of its lines
# prefixes the model cards ask for: (question, passage)
PREFIX = {"e5-small": ("query: ", "passage: "), "arctic-m": ("query: ", "")}


@dataclass
class Question:
    pack: str
    text: str
    language: str
    document: str | None  # None: nothing in the pack answers it
    document_language: str | None = None
    lines: set[int] = field(default_factory=set)

    @property
    def split(self) -> str:
        return "dev" if self.pack in DEV else "heldout"


def load() -> tuple[dict[str, list[dict]], list[Question]]:
    """Packs (their documents) and questions; a document name in ``questions.txt`` must match one file."""
    packs = json.loads((GOLD / "packs.json").read_text())
    out = []
    for raw in (GOLD / "questions.txt").read_text().splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        pack, doc, lines, lang, text = raw.split("|")
        if doc == "-":
            out.append(Question(pack, text, lang, None))
            continue
        (d,) = [d for d in packs[pack] if d["file"].startswith(doc)]
        out.append(Question(pack, text, lang, d["file"], d["language"], {int(i) for i in lines.split(",")}))
    return packs, out


def read(doc: dict) -> list[Passage]:
    """The document's passages as the app reads them, kept in ``var/qa``."""
    path = CACHE / f"{doc['file']}.pkl"
    if not path.exists():
        data = _source(doc["file"], doc["sha256"])
        if data is None:
            raise SystemExit(f"{doc['file']}: not found or changed; run data/specimens/tools/fetch.py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pickle.dumps(passages(0, doc["file"], layout.read_pdf(data))))
    return pickle.loads(path.read_bytes())  # noqa: S301  (our own cache)


class Pack:
    def __init__(self, docs: list[dict]) -> None:
        self.docs = docs
        self.items: list[Passage] = []
        self.gold_id: list[tuple[str, int]] = []
        for n, d in enumerate(docs):
            ps = [replace(p, document_id=n) for p in read(d)]  # one id per document, as in the app
            self.items += ps
            self.gold_id += [(d["file"], i) for i in range(len(ps))]
        self.index = Index([replace(p, title="") for p in self.items])
        self.titled = Index(self.items)


_MODEL: dict[str, object] = {}
INDEX_SECONDS: dict[str, float] = {}


def model(name: str, kind: type) -> object:
    if name not in _MODEL:
        _MODEL[name] = kind(MODELS / name)
    return _MODEL[name]


def vectors(pack: Pack, name: str) -> np.ndarray:
    """One vector per passage, kept per document in ``var/qa`` so a longer run reuses a shorter one."""
    prefix = PREFIX.get(name, ("", ""))[1]
    out = []
    for doc in pack.docs:
        texts = [prefix + hybrid.text(p) for p in pack.items if pack.docs[p.document_id] is doc]
        key = hashlib.sha256("\x00".join([name, *texts]).encode()).hexdigest()[:20]
        path = CACHE / f"{name}-{key}.npz"
        if not path.exists():
            enc = model(name, semantic.Encoder)
            t = time.perf_counter()
            v = enc.encode(texts)
            np.savez(path, v=v, seconds=time.perf_counter() - t)
        z = np.load(path)
        INDEX_SECONDS[name] = INDEX_SECONDS.get(name, 0.0) + float(z["seconds"])
        out.append(z["v"])
    return np.concatenate(out)


def candidates(pack: Pack, vecs: dict, search: str, q: str) -> list[tuple[int, float]]:
    lists = []
    for one in search.split("|"):
        if one in KEYWORD:
            index = pack.titled if one == "bm25t" else pack.index
            lists.append(index.ranked(q)[: hybrid.POOL])
        else:
            qv = model(one, semantic.Encoder).encode([PREFIX.get(one, ("", ""))[0] + q])[0]
            s = vecs[one] @ qv
            lists.append([(int(i), float(s[i])) for i in np.argsort(-s)[: hybrid.POOL]])
    if len(lists) == 1:
        return lists[0]
    return [(i, -float(n)) for n, i in enumerate(hybrid.fuse(*[[i for i, _ in x] for x in lists]))]


def near(at: tuple[str, int], right: set[tuple[str, int]]) -> bool:
    """The answer is on the shown line or within two printed lines of it: in view when the page opens."""
    return any(at[0] == f and abs(at[1] - n) <= 2 for f, n in right)


def ask(pack: Pack, q: str) -> list[tuple[int, float]]:
    """The lines the app itself cites, refusal rule included; empty when it says "not in the documents"."""
    at = {(p.document_id, p.page, p.bbox, p.text): i for i, p in enumerate(pack.items)}
    cited = answer.ask(q, pack.items).citations
    return [(at[c.document_id, c.page, c.bbox, c.text], 1.0) for c in cited]


def run(method: str, packs: dict, questions: list[Question]) -> list[dict]:
    search, _, rr = method.partition("+")
    out = []
    for name, docs in packs.items():
        pack = Pack(docs)
        vecs = {m: vectors(pack, m) for m in search.split("|") if m not in KEYWORD | {"app"}}
        for q in (q for q in questions if q.pack == name):
            t = time.perf_counter()
            cand = ask(pack, q.text) if search == "app" else candidates(pack, vecs, search, q.text)
            pool = [i for i, _ in cand]
            top = cand[0][1] if cand else 0.0
            if rr:
                s = model(rr, semantic.Reranker).scores(
                    q.text, [hybrid.pair_text(pack.items[i]) for i in pool]
                )
                top = max(s)  # what the refusal threshold looks at
                cand = hybrid.order(pool, s, pack.items)
            shown = cand[:5]
            right = {(q.document, n) for n in q.lines}
            hit = [pack.gold_id[i] in right for i, _ in shown]
            out.append(
                {
                    "method": method,
                    "split": q.split,
                    "q": q.text,
                    "doc": q.document,
                    "cross": q.document is not None and q.language != q.document_language,
                    "rank": hit.index(True) + 1 if True in hit else None,
                    "near": any(near(pack.gold_id[i], right) for i, _ in shown),
                    "pool": any(pack.gold_id[i] in right for i in pool),
                    "right_doc": bool(shown) and pack.gold_id[shown[0][0]][0] == q.document,
                    "refused": not shown,
                    "top": top,
                    "seconds": time.perf_counter() - t,
                    "ranked": [(*pack.gold_id[i], round(float(s), 4)) for i, s in cand],
                }
            )
    return out


def auc(rows: list[dict]) -> float:
    yes = [r["top"] for r in rows if r["doc"]]
    no = [r["top"] for r in rows if not r["doc"]]
    return sum((a > b) + 0.5 * (a == b) for a in yes for b in no) / (len(yes) * len(no))


def summary(rows: list[dict]) -> dict:
    a = [r for r in rows if r["doc"]]
    by_doc: dict[str, list[int]] = {}
    for r in a:
        by_doc.setdefault(r["doc"], []).append(r["rank"] is not None)
    share = lambda ok, of: round(100 * sum(map(bool, ok)) / of, 1) if of else None  # noqa: E731
    cross = [r for r in a if r["cross"]]
    lo, hi = cluster_bootstrap([(sum(v), len(v)) for v in by_doc.values()])
    return {
        "n": len(a),
        "@1": share((r["rank"] == 1 for r in a), len(a)),
        "@5": share((r["rank"] for r in a), len(a)),
        "@5 95%": f"{100 * lo:.0f}-{100 * hi:.0f}",
        "@5 near": share((r["near"] for r in a), len(a)),
        "@5 same language": share((r["rank"] for r in a if not r["cross"]), len(a) - len(cross)),
        "@5 other language": share((r["rank"] for r in cross), len(cross)),
        "pool": share((r["pool"] for r in a), len(a)),
        "right document first": share((r["right_doc"] for r in a), len(a)),
        "refused, rightly": share((r["refused"] for r in rows if not r["doc"]), len(rows) - len(a)),
        "refused, wrongly": share((r["refused"] for r in a), len(a)),
        "AUC": round(auc(rows), 2),
        "s/question": round(sorted(r["seconds"] for r in rows)[len(rows) // 2], 2),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("methods", nargs="+")
    ap.add_argument("--json", type=Path, help="write every question's result here")
    ap.add_argument(
        "--max-lines", type=int, help="leave out longer documents and their questions (slow models)"
    )
    ap.add_argument("--dev", action="store_true", help="dev packs only: to choose, not to quote")
    a = ap.parse_args()
    packs, questions = load()
    if a.dev:
        packs = {k: v for k, v in packs.items() if k in DEV}
        questions = [q for q in questions if q.pack in DEV]
    if a.max_lines:
        packs = {k: [d for d in v if len(read(d)) <= a.max_lines] for k, v in packs.items()}
        kept = {(k, d["file"]) for k, v in packs.items() for d in v}
        questions = [q for q in questions if q.document is None or (q.pack, q.document) in kept]
    every, head = [], None
    for m in a.methods:
        rows = run(m, packs, questions)
        every += rows
        for split in ("dev",) if a.dev else ("dev", "heldout"):
            s = summary([r for r in rows if r["split"] == split])
            if head is None:
                head = list(s)
                print("| method | split | " + " | ".join(head) + " |\n|" + "---|" * (len(head) + 2))
            print(
                f"| {m.replace('|', ' or ')} | {split} | " + " | ".join(str(v) for v in s.values()) + " |",
                flush=True,
            )
    for m, s in INDEX_SECONDS.items():
        print(f"{m}: index {s:.0f} s for all packs")
    if a.json:
        a.json.write_text(json.dumps(every, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
