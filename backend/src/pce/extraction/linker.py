"""Learned header linker (SC-5.50): which words around a fee figure name it.

For every figure cell the grid reader finds, a gradient-boosted classifier scores each nearby text cell
"is this part of the figure's label?" from geometry, font and text-shape features (plus whether the grid
reader already used it). The chosen cells, in reading order, form the label. Trained on the public gold
and tuning pages (``pce.evaluation.train_linker``); on three fresh sets it found 82-92% of fees alone, and
its figures that the app misses lift the app by 4-7 points (SC-17.22).

The model is a scikit-learn pickle shipped in ``data/linker.pkl``. It is loaded only when its SHA-256 equals
``MODEL_SHA256``, so a swapped file is refused rather than unpickled. ``PCE_LINKER=off`` disables the step.
"""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import os
import re
import threading
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ..errors import PceError
from . import grid
from .layout import PageInfo
from .models import Evidence, Fact, Review
from .vocab import map_fee_label

MODEL = Path(__file__).parent / "data" / "linker.pkl"
MODEL_SHA256 = "60b1617ee90ebd78de894c2b466e2b797ec16b9f93f8f6735f31aa28657eed92"
THR = 0.3  # a cell joins the label above this probability (chosen on the tuning pages, 18 Dec)
NUM_RE = re.compile(r"^(\d+(\.\d+)*\.?|[ivxIVX]{1,4}\)|[a-zA-Z]\))\s+\S")
log = logging.getLogger(__name__)
_LOCK = threading.Lock()
_MODEL = None


class ModelRefused(PceError):
    """The model file is missing or is not the pinned one."""


def available() -> bool:
    return (
        os.environ.get("PCE_LINKER", "on").lower() != "off"
        and importlib.util.find_spec("sklearn") is not None
        and MODEL.is_file()
    )


def load(path: Path, sha256: str):
    data = path.read_bytes() if path.is_file() else b""
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ModelRefused(f"{path.name}: not the pinned linker model")
    import pickle

    return pickle.loads(data)  # noqa: S301 - only the file whose hash is pinned in code


def _model():
    global _MODEL
    with _LOCK:
        if _MODEL is None:
            _MODEL = load(MODEL, MODEL_SHA256)
        return _MODEL


def parse(pdf: bytes | str, page_no: int):
    lines, width = grid.page_lines(pdf, page_no)
    body = grid._body_size(lines)
    cols = grid._page_columns(lines, width)
    cells = [c for r in lines for c in r]
    isval = {id(c): bool(c.nums and grid._is_value_cell(c)) for c in cells}
    heading = {id(c): grid._is_heading(r, body, cols, grid._col_of(c.x0, cols)) for r in lines for c in r}
    return lines, cells, isval, heading, body, cols, width


def pair_feats(v, t, lines, isval, heading, body, cols, width, n_vals_row, nearest_left, nearest_above):
    lh = body * 1.6
    ov = max(0.0, min(t.x1, v.x1) - max(t.x0, v.x0)) / max(1.0, min(t.x1 - t.x0, v.x1 - v.x0))
    lo, hi = sorted((t.line, v.line))
    vlines = sum(1 for k in range(lo + 1, hi) if any(isval[id(d)] for d in lines[k]))
    return [
        (t.x0 - v.x0) / width,
        (t.x1 - v.x1) / width,
        (t.xc - v.xc) / width,
        (v.top - t.top) / lh,
        ov,
        int(t.line == v.line),
        int(t.x1 <= v.x0 + 1),
        vlines,
        (hi - lo - 1) - vlines,
        sum(1 for k in range(lo + 1, hi) for d in lines[k] if heading[id(d)]),
        int(grid._col_of(t.x0, cols) == grid._col_of(v.x0, cols)),
        int(t.bold),
        t.size / body,
        int(bool(NUM_RE.match(t.text))),
        min(len(t.text), 120),
        len(t.text.split()),
        int(bool(t.nums)),
        int(heading[id(t)]),
        int(t.text.rstrip().endswith(":")),
        int(t.text[:1].islower()),
        sum(1 for d in lines[t.line] if isval[id(d)]),
        len(lines[t.line]),
        n_vals_row,
        int(id(t) == nearest_left),
        int(id(t) == nearest_above),
        t.x0 / width,
        (t.x1 - t.x0) / width,
        int(bool(re.search(r"%|‰", t.text))),
        int(bool(re.search(r"\b(CHF|EUR|USD|GBP)\b|€|\$", t.text))),
    ]


def candidates(v, lines, isval, heading, body, cols, width, glabel=None):
    """Text cells that could belong to figure cell ``v``'s label, each with its features."""
    li = v.line
    n_vals_row = sum(1 for d in lines[li] if isval[id(d)])
    left = [d for d in lines[li] if d.x1 <= v.x0 + 1 and not isval[id(d)]]
    nearest_left = id(max(left, key=lambda d: d.x1)) if left else None
    nearest_above = None
    for k in range(li - 1, max(-1, li - 40), -1):
        ov = [d for d in lines[k] if not isval[id(d)] and d.x0 < v.x1 + 2 and d.x1 > v.x0 - 2]
        if ov:
            nearest_above = id(ov[0])
            break
    out = []
    for k in range(max(0, li - 45), min(len(lines), li + 5)):
        for t in lines[k]:
            if t is v or isval[id(t)] or not re.search(r"[A-Za-zÀ-ÿ]{2,}|%", t.text):
                continue
            if k > li and not (t.x1 <= v.x0 + 1):
                continue  # below the figure: only a wrapped label in the label column
            f = pair_feats(
                v, t, lines, isval, heading, body, cols, width, n_vals_row, nearest_left, nearest_above
            )
            f.append(int(bool(glabel) and t.text in glabel))
            out.append((t, f))
    return out


def find_cell(cells, isval, bbox):
    cx, cy = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2
    for c in cells:
        if isval[id(c)] and c.x0 - 2 <= cx <= c.x1 + 2 and c.top - 2 <= cy <= c.bottom + 2:
            return c
    return None


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"\w+", s.lower()) if len(w) > 2}


def _agree(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    return bool(wa and wb) and 2 * len(wa & wb) >= min(len(wa), len(wb))


def run_page(pdf: bytes | str, page_no: int = 1) -> list[dict]:
    """The grid reader's figures on one text-layer page, relabelled by the model. Each item: value, rate,
    currency, label, bbox (PDF points, top-left), snippet, sure (grid and linker labels agree)."""
    import numpy as np

    model = _model()
    lines, cells, isval, heading, body, cols, width = parse(pdf, page_no)
    items = grid.run_page(pdf, page_no, (lines, width))
    cache: dict[int, tuple[str, list] | None] = {}
    for it in items:
        if it.get("feat", {}).get("prose"):
            continue  # a figure in running text keeps the grid reader's sentence
        v = find_cell(cells, isval, it["bbox"])
        if v is None:
            continue
        if id(v) not in cache:
            cand = candidates(v, lines, isval, heading, body, cols, width, it["label"])
            if not cand:
                cache[id(v)] = None
                continue
            p = model.predict_proba(np.array([f for _, f in cand], dtype=float))[:, 1]
            chosen = sorted(
                [t for (t, _), pp in zip(cand, p, strict=True) if pp >= THR], key=lambda d: (d.top, d.x0)
            )
            own = re.sub(r"\s+", " ", re.sub(r"[\d'’.,%‰()+\-–]+|\b(CHF|EUR|USD|GBP)\b", " ", v.text)).strip()
            label = " ".join([d.text for d in chosen] + ([own] if re.search(r"[A-Za-zÀ-ÿ]{2,}", own) else []))
            cache[id(v)] = (label, chosen)
        if cache[id(v)] is None:
            continue
        label, _ = cache[id(v)]
        grid_label = it["label"]
        it["label"] = label
        it["sure"] = bool(it.get("sure")) and _agree(label, grid_label)
    return items


def _holds(outer: list[float], inner: list[float]) -> bool:
    """The centre of ``inner`` lies in ``outer``, give or take 4 points."""
    cx, cy = (inner[0] + inner[2]) / 2, (inner[1] + inner[3]) / 2
    return outer[0] - 4 <= cx <= outer[2] + 4 and outer[1] - 4 <= cy <= outer[3] + 4


def _same_size(value: Decimal, fact: Fact) -> bool:
    try:
        return fact.value is not None and abs(Decimal(fact.value)) == abs(value)
    except InvalidOperation:
        return False


def _known(value: Decimal, box: list[float], fact: Fact) -> bool:
    """Same figure as an existing fact: equal size and its centre inside this box (the factory's rule)."""
    b = fact.evidence.bbox if fact.evidence else None
    return b is not None and _same_size(value, fact) and _holds(box, b)


def _letters(text: str) -> set[str]:
    return set(re.findall(r"[^\W\d_]{3,}", text.lower()))


def _row_read(it: dict, box: list[float], items: list[dict], fact: Fact) -> bool:
    """The price list parser already read this figure: its evidence is the whole printed row, which holds the
    figure's box. A row that prints the same figure in two columns is read once, so nothing is dropped there.
    The row's own words win over a label the linker took from another row; section words the linker found in
    front of them are added ("Transactions › Brokerage"). Any other difference is left for a person."""
    b = fact.evidence.bbox if fact.evidence else None
    value, label = it["value"], it["label"]
    if (
        fact.kind != "fee_rule"
        or b is None
        or not _same_size(Decimal(str(value)), fact)
        or not _holds(b, box)
    ):
        return False
    if sum(o.get("value") == value and _holds(b, o["bbox"]) for o in items) != 1:
        return False
    *path, row = fact.label.split(" › ")
    if not _letters(row) & _letters(label) or _letters(label) <= _letters(fact.label):
        return True
    if path or not label.endswith(row):
        return False
    fact.label = f"{label.removesuffix(row).strip()} › {row}"
    return True


def _in_read_table(box: list[float], boxes: list[list[float]]) -> bool:
    """Shares a row or a column with a figure the app read: a cell of a table the app read only in part.
    Linker figures elsewhere (scenario tables, dates, prose) were ~90% noise for the reviewer."""
    return any(
        min(box[3], b[3]) - max(box[1], b[1]) > 0 or min(box[2], b[2]) - max(box[0], b[0]) > 0 for b in boxes
    )


def _merge_label(fact: Fact, label: str) -> None:
    """Append the linker label to a figure another step reported when it names words that label lacks (the
    column header or group a geometric rule missed). Never removes a word or changes the value."""
    have = _letters(f"{fact.label} {fact.evidence.snippet if fact.evidence else ''}")
    if fact.extra.get("label_source") == "linker" or not (_letters(label) - have):
        return
    fact.extra.setdefault("label_rule", fact.label)
    fact.label = f"{fact.label} | {label[:140]}"


def extras(data: bytes, pages: list[PageInfo], known: list[Fact]) -> list[Fact]:
    """Linker figures on text-layer pages that no other step reported, in a table the app read in part, all
    for a person to confirm (SC-5.50; measured in docs/research/MODEL_FACTORY.md §10.3). A figure another
    step already reported keeps its fact; the linker's header words it lacks are appended to its label."""
    out: list[Fact] = []
    for page in pages:
        if page.engine != "pdfplumber-text":
            continue
        on_page = [f for f in known if f.evidence and f.evidence.page == page.number and f.evidence.bbox]
        if not on_page:
            continue
        boxes = [f.evidence.bbox for f in on_page]
        try:
            items = run_page(data, page.number)
        except Exception:
            log.warning("linker step failed on page %d", page.number, exc_info=True)
            continue
        for i, it in enumerate(items):
            value, box = it.get("value"), [round(x, 2) for x in it["bbox"]]
            if value is None or not _in_read_table(box, boxes):
                continue
            same = [f for f in on_page + out if _known(Decimal(str(value)), box, f)]
            for f in same:
                _merge_label(f, it["label"])
            if same or any(_row_read(it, box, items, f) for f in on_page):
                continue
            out.append(
                Fact(
                    key=f"linker:{page.number}:{i}",
                    kind="fee_mention",
                    field="rate_pct" if it.get("rate") else "amount",
                    label=it["label"][:200],
                    value=str(value),
                    currency=it.get("currency"),
                    fee_code=map_fee_label(it["label"]),
                    measurement="observed_in_document",
                    extra={"label_source": "linker"},
                    evidence=Evidence(
                        page=page.number,
                        bbox=box,
                        page_width=page.width,
                        page_height=page.height,
                        snippet=it.get("snippet", "")[:200],
                        engine="pdfplumber-text",
                    ),
                    review=Review(status="needs_review", reasons=["linker_only"]),
                )
            )
    return out
