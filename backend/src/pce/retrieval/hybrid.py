"""Document search with local models: keywords and meaning find candidates, a reranker orders them (SC-21.4).

1. Two lists of candidates: the keyword index, and the lines whose embedding is nearest to the question's
   (finds "Depotgebühr" for "safekeeping charge"). Both see the document's title. Fused by rank.
2. The reranker reads the question with each candidate and scores how well it answers.
3. A best score under ``MIN_SCORE`` means the documents do not answer the question, unless a line prints the
   very fee type the question names.

Choices and accuracy: docs/research/QA_SEARCH.md. Everything runs in this process; without the model folders
or the memory for them ``available()`` is False and the keyword search answers alone.
"""

from __future__ import annotations

import hashlib
import os
import threading
from itertools import groupby
from pathlib import Path

import numpy as np

from ..extraction.layout import _memory_limit_mb
from . import index, semantic
from .index import CACHE_DOCS, FIGURE_BOOST, Index, Passage, fee_code, prints_figure

DEFAULT_DIR = Path(__file__).resolve().parents[4] / "var" / "models" / "search"
MIN_MEMORY_MB = 2000  # measured 24 Dec: search alone peaks at 1.0 GB, next to the API and the scan reader
POOL = 50  # candidates each list hands on
RRF = 60  # the usual constant of reciprocal rank fusion
MIN_SCORE = 0.2  # chosen on the dev packs
MIN_NAMED = 0.02  # enough for a line that names the very fee type the question names
QUERY, PASSAGE = "query: ", "passage: "  # the prefixes the embedding model was trained with

_LOCK = threading.Lock()
_MODELS: dict[Path, object] = {}
_VECTORS: dict[int, tuple[str, np.ndarray]] = {}  # per document: hash of its texts, one vector per line


def folder() -> Path:
    return Path(os.environ.get("PCE_SEARCH_MODELS") or DEFAULT_DIR)


def available() -> bool:
    """Both models on disk and enough memory. ``PCE_SEARCH_MODELS=off`` turns them off."""
    limit = _memory_limit_mb()
    if limit is not None and limit < MIN_MEMORY_MB:
        return False
    return all((folder() / m / "model.onnx").is_file() for m in ("encoder", "reranker"))


def _model(name: str, kind: type):
    path = folder() / name
    if path not in _MODELS:
        _MODELS[path] = kind(path)
    return _MODELS[path]


def text(p: Passage) -> str:
    return f"{p.title} | {p.context}"


def pair_text(p: Passage) -> str:
    """What the reranker reads: the line first, so it is told apart from its neighbours."""
    return f"{p.text} (context: {p.context}; document: {p.title})"


def vectors(items: list[Passage]) -> np.ndarray:
    """One vector per line, computed once per document and kept in memory until ``forget``."""
    out = []
    for did, group in groupby(items, key=lambda p: p.document_id):
        texts = [PASSAGE + text(p) for p in group]
        key = hashlib.sha256("\x00".join(texts).encode()).hexdigest()
        with _LOCK:  # one document at a time: a second request waits for the first one's work
            if _VECTORS.get(did, ("",))[0] != key:
                _VECTORS[did] = (key, _model("encoder", semantic.Encoder).encode(texts))
            out.append(_VECTORS[did][1])
            while len(_VECTORS) > CACHE_DOCS:
                del _VECTORS[next(iter(_VECTORS))]
    return np.concatenate(out)


def warm(document_id: int, filename: str, sha256: str, path: str) -> None:
    """Index a stored PDF ahead of the first question (a few seconds for a long one)."""
    if available() and path.lower().endswith(".pdf"):
        vectors(index.document_passages(document_id, filename, sha256, path))


def forget(document_id: int) -> None:
    """Drop everything searchable of a document (erasure)."""
    index.forget(document_id)
    with _LOCK:
        _VECTORS.pop(document_id, None)


def fuse(*lists: list[int]) -> list[int]:
    """Reciprocal rank fusion: a line high on either list, or present on both, comes first."""
    score: dict[int, float] = {}
    for ranked in lists:
        for rank, i in enumerate(ranked):
            score[i] = score.get(i, 0.0) + 1 / (RRF + rank)
    return sorted(score, key=lambda i: -score[i])


def order(pool: list[int], scores: list[float], items: list[Passage]) -> list[tuple[int, float]]:
    """Best first. A label and its figure often sit on two lines: the one with the figure is favoured."""
    boost = [
        s * (FIGURE_BOOST if prints_figure(items[i].text) else 1) for i, s in zip(pool, scores, strict=True)
    ]
    return sorted(zip(pool, boost, strict=True), key=lambda x: -x[1])


def search(question: str, items: list[Passage], k: int) -> list[Passage]:
    """The ``k`` lines that answer the question best, or none when no line answers it."""
    if not items:
        return []
    words = [i for i, _ in Index(items).ranked(question)[:POOL]]
    all_vectors = vectors(items)
    with _LOCK:
        asked = _model("encoder", semantic.Encoder).encode([QUERY + question])[0]
        reranker = _model("reranker", semantic.Reranker)
    pool = fuse(words, np.argsort(-(all_vectors @ asked))[:POOL].tolist())
    scores = reranker.scores(question, [pair_text(items[i]) for i in pool])
    best = order(pool, scores, items)
    if max(scores) < MIN_SCORE:
        # unsure, but the app's own vocabulary may know that a line prints the fee type asked for
        asked_fee = fee_code(question)
        named = {
            i
            for i in pool
            if asked_fee and prints_figure(items[i].text) and fee_code(items[i].text) == asked_fee
        }
        best = [(i, s) for i, s in best if i in named and s >= MIN_NAMED]
    return [items[i] for i, _ in best[:k]]
