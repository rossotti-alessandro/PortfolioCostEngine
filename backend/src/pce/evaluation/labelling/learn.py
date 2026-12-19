"""Learned deciders: is this printed number a fee figure? Trained on labelled pages, numpy/scipy only.

- ``Linear``: logistic regression on hashed context features (words, word pairs and character 4-grams per
  context piece, tagged with the piece they came from) plus the number's shape (rate or amount, currency,
  size, separators, position) and the finder's vocabulary flags per piece.
- ``Knn``: the k most similar labelled numbers (TF-IDF of character n-grams of the chosen context), cosine.
- ``Embedder``: a small multilingual sentence model (local weights), its vectors fed to ``Linear``/``Knn``.

Training data never includes a page the method is scored on: dev pages are scored out-of-fold (documents
grouped), held-out pages by a model trained on dev + ocrbench pages only.
"""

from __future__ import annotations

import itertools
import math
import re
import zlib
from collections.abc import Sequence

import numpy as np
from scipy import optimize, sparse

from ...extraction import finder
from .context import Candidate

DIM = 1 << 18
_WORD = re.compile(r"[^\W\d_]{2,}|%|‰|\d+[.,]?\d*")
FLAGS = {
    "fee": finder.FEE_WORDS,
    "notfee": finder.NOT_FEE,
    "scen": finder.SCENARIO,
    "invest": finder.INVESTED,
    "isin": finder.ISIN_CODE,
    "pct": finder.PERCENT_HEADER,
    "ccy": finder.CURRENCY_HEADER,
}


def _h(s: str) -> int:
    return zlib.crc32(s.encode()) % DIM


def shape(c: Candidate) -> list[str]:
    n = c.num
    v = abs(float(n.value))
    mag = "z" if v == 0 else str(max(-3, min(7, math.floor(math.log10(v)))))
    out = [
        f"unit={n.unit or '-'}",
        f"ccy={n.currency or '-'}",
        f"fmt={n.formatted}",
        f"acc={c.accepted}",
        f"weak={c.weak}",
        f"tab={c.in_table}",
        f"mag={mag}",
        f"int={n.value == n.value.to_integral_value()}",
        f"x={int(c.x_rel * 5)}",
        f"neg={n.value < 0 or '(' in n.text}",
        f"year={1900 <= v <= 2100 and not n.formatted}",
    ]
    return out


def tokens(c: Candidate, parts: Sequence[str], chars: bool = True, flags: bool = True) -> list[str]:
    out = shape(c)
    for p in parts:
        t = c.ctx.get(p, "").lower()
        if not t:
            out.append(f"{p}:EMPTY")
            continue
        ws = _WORD.findall(t)
        out += [f"{p}:{w}" for w in ws]
        out += [f"{p}:{a}_{b}" for a, b in itertools.pairwise(ws)]
        if chars and p in ("own", "row", "hdr", "hdrs", "labcol", "group"):
            s = f" {t} "
            out += [f"{p}#{s[i : i + 4]}" for i in range(len(s) - 3)]
        if flags:
            out += [f"{p}!{k}" for k, rx in FLAGS.items() if rx.search(t)]
    return out


def matrix(cands: Sequence[Candidate], parts: Sequence[str], **kw) -> sparse.csr_matrix:
    rows, cols = [], []
    for i, c in enumerate(cands):
        for j in {_h(t) for t in tokens(c, parts, **kw)}:
            rows.append(i)
            cols.append(j)
    data = np.ones(len(rows), dtype=np.float32)
    m = sparse.csr_matrix((data, (rows, cols)), shape=(len(cands), DIM))
    m.data = np.ones_like(m.data)
    return m


class Linear:
    """L2-regularised logistic regression, fitted with L-BFGS (no scikit-learn in the app)."""

    def __init__(self, c: float = 1.0):
        self.c = c
        self.w: np.ndarray | None = None

    def fit(self, x, y: np.ndarray) -> Linear:
        self.cols = np.unique(x.indices) if sparse.issparse(x) else None
        if self.cols is not None:  # only features seen in training: a much smaller weight vector
            x = x[:, self.cols]
        x = (
            sparse.hstack([x, np.ones((x.shape[0], 1))]).tocsr()
            if sparse.issparse(x)
            else np.hstack([x, np.ones((x.shape[0], 1))])
        )
        pos = max(y.mean(), 1e-3)
        sw = np.where(y == 1, 0.5 / pos, 0.5 / (1 - pos))  # balanced classes

        def f(w):
            z = x @ w
            p = 1 / (1 + np.exp(-np.clip(z, -30, 30)))
            loss = -np.sum(sw * (y * np.log(p + 1e-12) + (1 - y) * np.log(1 - p + 1e-12)))
            loss += 0.5 / self.c * np.dot(w[:-1], w[:-1])
            g = x.T @ (sw * (p - y))
            g = np.asarray(g).ravel()
            g[:-1] += w[:-1] / self.c
            return loss, g

        w0 = np.zeros(x.shape[1])
        self.w = optimize.minimize(f, w0, jac=True, method="L-BFGS-B", options={"maxiter": 300}).x
        return self

    def predict(self, x) -> np.ndarray:
        assert self.w is not None
        if self.cols is not None:
            x = x[:, self.cols]
        z = x @ self.w[:-1] + self.w[-1]
        return 1 / (1 + np.exp(-np.clip(np.asarray(z).ravel(), -30, 30)))


def _norm_rows(m):
    if sparse.issparse(m):
        n = np.sqrt(np.asarray(m.multiply(m).sum(axis=1)).ravel()) + 1e-9
        return sparse.diags(1 / n) @ m
    return m / (np.linalg.norm(m, axis=1, keepdims=True) + 1e-9)


def char_matrix(texts: Sequence[str], idf: dict[int, float] | None = None):
    """TF-IDF of character 3-5-grams (hashed); returns (matrix, idf)."""
    rows, cols, vals = [], [], []
    grams = []
    for t in texts:
        s = f" {t.lower()} "
        g: dict[int, int] = {}
        for n in (3, 4, 5):
            for i in range(len(s) - n + 1):
                k = _h(s[i : i + n])
                g[k] = g.get(k, 0) + 1
        grams.append(g)
    if idf is None:
        df: dict[int, int] = {}
        for g in grams:
            for k in g:
                df[k] = df.get(k, 0) + 1
        idf = {k: math.log((1 + len(grams)) / (1 + v)) + 1 for k, v in df.items()}
    for i, g in enumerate(grams):
        for k, v in g.items():
            if k in idf:
                rows.append(i)
                cols.append(k)
                vals.append((1 + math.log(v)) * idf[k])
    m = sparse.csr_matrix((vals, (rows, cols)), shape=(len(texts), DIM), dtype=np.float32)
    return _norm_rows(m), idf


class Knn:
    """Vote of the k most similar training numbers, weighted by cosine similarity."""

    def __init__(self, k: int = 7):
        self.k = k

    def fit(self, x, y: np.ndarray) -> Knn:
        self.x, self.y = _norm_rows(x), y.astype(float)
        return self

    def predict(self, x) -> np.ndarray:
        x = _norm_rows(x)
        out = np.empty(x.shape[0])
        for s in range(0, x.shape[0], 512):
            sim = x[s : s + 512] @ self.x.T
            sim = sim.toarray() if sparse.issparse(sim) else np.asarray(sim)
            idx = np.argpartition(-sim, min(self.k, sim.shape[1] - 1), axis=1)[:, : self.k]
            w = np.take_along_axis(sim, idx, axis=1).clip(min=0) + 1e-6
            out[s : s + 512] = (w * self.y[idx]).sum(1) / w.sum(1)
        return out


class Embedder:
    """multilingual-e5-small (MIT) from local Hugging Face weights, mean-pooled, CPU."""

    NAME = "intfloat/multilingual-e5-small"

    def __init__(self) -> None:
        import torch
        from transformers import AutoModel, AutoTokenizer

        self.torch = torch
        self.tok = AutoTokenizer.from_pretrained(self.NAME)
        self.model = AutoModel.from_pretrained(self.NAME).eval()

    def encode(self, texts: Sequence[str], batch: int = 64) -> np.ndarray:
        out = []
        with self.torch.no_grad():
            for s in range(0, len(texts), batch):
                enc = self.tok(
                    [f"query: {t}" for t in texts[s : s + batch]],
                    padding=True,
                    truncation=True,
                    max_length=96,
                    return_tensors="pt",
                )
                h = self.model(**enc).last_hidden_state
                m = enc["attention_mask"].unsqueeze(-1)
                v = (h * m).sum(1) / m.sum(1)
                out.append(self.torch.nn.functional.normalize(v, dim=-1).numpy())
        return np.vstack(out)
