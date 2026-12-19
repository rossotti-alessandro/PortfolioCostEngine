"""Method factory: thirty-two named multi-step fee-reading methods, scored on the same frozen page set.

A *method* is a whole recipe, from the PDF page to a list of fee figures with a review status: which
reader turns the page into words (text layer or OCR), which step finds the numbers and their labels
(rules, geometry, a table model, a local vision model, a learned linker), and which step decides what
a person must confirm. Hybrid methods combine the stored output of simpler ones (union, agreement,
majority vote, gating, routing by document family), so an ensemble costs no second reading.

    cd backend && uv run python -m pce.evaluation.factory.methods --set h5 [--methods app,app-table]
    uv run python -m pce.evaluation.factory.methods --list        # what each method does, in plain words

Page sets: ``gold`` and ``tune`` (data/gold), or a frozen fresh set under ``data/gold/fresh/<name>``
(pages.json, fees.json). A fresh set is scored once: every run on it is appended to its ``runs.jsonl``,
so a second look at the same set is visible in the record.

Nothing here calls a hosted model. The vision-language steps talk to a llama.cpp server on a loopback
address (``PCE_VLM_URL``, default http://127.0.0.1:8092); the table model runs in-process (Docling). A method
whose model, weights or lab code is missing is reported as skipped with the reason, never scored as zero.
Lab methods (learned linker, grid reader) live outside the app: ``PCE_LAB_METHODS`` names a folder whose
``<name>.py`` defines ``approach(unit) -> list[dict]`` (value, rate, label, bbox, sure, currency).
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import sys
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from ...extraction import finder, layout
from ...extraction.models import Evidence, Fact, Review
from ..metrics import words
from . import corpus, fusion, review, steps
from . import score as score_mod
from .score import score_unit
from .stats import cluster_bootstrap, mcnemar_exact, paired_bootstrap

ROOT = corpus.ROOT
FRESH = ROOT / "data" / "gold" / "fresh"
OUT = ROOT / "var" / "factory" / "methods"
VLM_URL = os.environ.get("PCE_VLM_URL", "http://127.0.0.1:8092")
SEED = "h5-2026-12-19"  # fixes which pages a slow method samples; never change it after a set was scored
GATE_UNSURE = 0.30  # a page where more than this share of the app's figures need review is "hard"


class Skip(Exception):
    """The method cannot run on this machine or page; the message says why."""


@dataclass
class Method:
    name: str
    title: str
    how: str  # plain-language description, shown by --list and in the report
    run: Callable[[corpus.Unit], list[Fact]] | None = None  # a base method reads the page itself
    parts: tuple[str, ...] = ()  # a hybrid combines the stored output of these methods
    combine: Callable[[corpus.Unit, dict[str, list[Fact]]], tuple[list[Fact], tuple[str, ...]]] | None = None
    env: dict[str, str] = field(default_factory=dict)
    serial: bool = False  # uses the single local model server: one page at a time
    runtime: bool = True  # False: lab only (a ceiling, or code that is not in the app)
    adds: tuple[str, ...] = ()  # a base method that reuses these methods' stored output: their time counts


# ---------------------------------------------------------------- base steps


def _text_pages(unit: corpus.Unit) -> list[layout.PageInfo]:
    return steps.read(unit, "text")[0]


def _app(unit: corpus.Unit) -> list[Fact]:
    return steps.locate_production(unit, [])


def _app_on(condition: str) -> Callable[[corpus.Unit], list[Fact]]:
    def run(unit: corpus.Unit) -> list[Fact]:
        path = unit.pdf.with_name(f"{condition}.pdf")
        if not path.exists():
            seed = int.from_bytes(unit.page_id.encode()[:4], "big")
            path.write_bytes(corpus._make(unit.pdf.read_bytes(), condition, seed))
        copy = corpus.Unit(unit.page_id, unit.doc, unit.family, unit.language, condition, path, unit.gold)
        return steps.locate_production(copy, [])

    return run


def _finder(unit: corpus.Unit) -> list[Fact]:
    pages = _text_pages(unit)
    facts = steps.locate_finder(unit, pages)
    steps.check("rules", unit, facts, pages)
    return facts


def _finder_regions(unit: corpus.Unit) -> list[Fact]:
    from ...extraction import regions

    if not regions.available():
        raise Skip("layout model weights not on disk (PCE_LAYOUT_MODEL)")
    pages = _text_pages(unit)
    found = regions.detect_pdf(unit.pdf.read_bytes())
    regs = {n: [(r.kind, r.bbox) for r in rs] for n, rs in found.items()}
    facts = [f for f in finder.find_fees(pages, regs) if f.value is not None]
    steps.check("rules", unit, facts, pages)
    return facts


def _app_crops(unit: corpus.Unit) -> list[Fact]:
    facts = _app(unit)
    steps.check("crops", unit, facts, _text_pages(unit))  # a second OCR reading of every value's crop
    return facts


def _vlm_page(unit: corpus.Unit) -> list[Fact]:
    from . import local_vlm

    try:
        text, _ = local_vlm.ask(local_vlm.check_url(VLM_URL), local_vlm.page_png(unit.pdf))
    except OSError as e:
        raise Skip(f"no local vision model server at {VLM_URL}") from e
    pages = _text_pages(unit)
    facts = steps.pin_answers(local_vlm.parse(text), pages)
    for f in facts:  # a figure the model names but the page does not print where it says is never accepted
        ok = f.extra.get("pinned") and not f.extra.get("ambiguous")
        f.review = Review(
            status="accepted" if ok else "needs_review", reasons=[] if ok else ["model_unpinned"]
        )
    return facts


def _review(rag: bool) -> Callable[[corpus.Unit], list[Fact]]:
    def run(unit: corpus.Unit) -> list[Fact]:
        got = {}
        for r in fusion.READERS:
            d = _load(CURRENT_SET, r, unit)
            if d is None:
                raise Skip(f"{r} has no stored output on this page")
            got[r] = d["facts"]
        try:
            return review.judged(unit, got, VLM_URL, rag)
        except fusion.NoModel as e:
            raise Skip(str(e)) from e
        except OSError as e:  # never store a page the judge did not see
            raise Skip(f"no local model server at {VLM_URL}") from e

    return run


def _lab(name: str) -> Callable[[corpus.Unit], list[Fact]]:
    def run(unit: corpus.Unit) -> list[Fact]:
        folder = os.environ.get("PCE_LAB_METHODS")
        path = Path(folder or "-") / f"{name}.py"
        if not path.exists():
            raise Skip(f"lab method {name} not found (set PCE_LAB_METHODS)")
        spec = importlib.util.spec_from_file_location(f"lab_{name}", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return [_item_fact(i, it) for i, it in enumerate(mod.approach(unit))]

    return run


def _item_fact(i: int, it: dict) -> Fact:
    rate = bool(it.get("rate"))
    return Fact(
        key=f"lab{i}",
        kind="fee_rule",
        field="rate_pct" if rate else "amount",
        label=it.get("label", ""),
        value=str(it["value"]) if it.get("value") is not None else None,
        currency=it.get("currency"),
        evidence=Evidence(page=1, bbox=it.get("bbox"), snippet=it.get("snippet", ""), engine="lab"),
        review=Review(status="accepted" if it.get("sure") else "needs_review"),
    )


# ---------------------------------------------------------------- combining stored outputs


def _num(f: Fact) -> Decimal | None:
    try:
        return abs(Decimal(str(f.value))) if f.value is not None else None
    except InvalidOperation:
        return None


def _words(s: str | None) -> set[str]:
    return {w for w in "".join(c.lower() if c.isalnum() else " " for c in s or "").split() if len(w) > 2}


def _near(a: Fact, b: Fact) -> bool:
    x, y = a.evidence.bbox if a.evidence else None, b.evidence.bbox if b.evidence else None
    if x and y:
        cx, cy = (y[0] + y[2]) / 2, (y[1] + y[3]) / 2
        return x[0] - 4 <= cx <= x[2] + 4 and x[1] - 4 <= cy <= x[3] + 4
    wa, wb = _words(a.label), _words(b.label)
    return bool(wa and wb) and 2 * len(wa & wb) >= min(len(wa), len(wb))


def _same(a: Fact, b: Fact) -> bool:
    return _num(a) is not None and _num(a) == _num(b) and _near(a, b)


def _copy(f: Fact, status: str | None = None, reason: str | None = None) -> Fact:
    g = f.model_copy(deep=True)
    if status:
        g.review = Review(status=status, reasons=[reason] if reason else [])
    return g


def _unsure(facts: list[Fact]) -> float:
    return sum(1 for f in facts if f.review and f.review.status == "needs_review") / max(len(facts), 1)


def union(first: str, second: str):
    """The first method's figures, plus the second's figures the first did not report (for review)."""

    def run(_u: corpus.Unit, got: dict[str, list[Fact]]):
        out = [_copy(f) for f in got[first]]
        for f in got[second]:
            if not any(_same(f, g) for g in got[first]):
                out.append(_copy(f, "needs_review", "only_second_method"))
        return out, (first, second)

    return run


def agree(first: str, second: str):
    """The first method's figures; accepted only where the second method reads the same number there."""

    def run(_u: corpus.Unit, got: dict[str, list[Fact]]):
        out = []
        for f in got[first]:
            ok = f.review is None or f.review.status != "needs_review"
            confirmed = any(_same(f, g) for g in got[second])
            out.append(
                _copy(
                    f,
                    "accepted" if ok and confirmed else "needs_review",
                    None if confirmed else "no_second_opinion",
                )
            )
        return out, (first, second)

    return run


def vote(*names: str, need: int = 2):
    """Every figure that at least ``need`` methods report at the same spot; first method's label."""

    def run(_u: corpus.Unit, got: dict[str, list[Fact]]):
        out: list[Fact] = []
        for name in names:
            for f in got[name]:
                if any(_same(f, g) for g in out):
                    continue
                backers = [n for n in names if n == name or any(_same(f, g) for g in got[n])]
                if len(backers) < need:
                    continue
                sure = sum(
                    1
                    for n in backers
                    for g in got[n]
                    if _same(f, g) and (g.review is None or g.review.status != "needs_review")
                )
                out.append(_copy(f, "accepted" if 2 * sure > len(names) else "needs_review", "split_vote"))
        return out, names

    return run


def gate(cheap: str, strong: str, extra: str):
    """The cheap method; on a hard page (many unsure figures) the strong one, which costs ``extra`` more."""

    def run(_u: corpus.Unit, got: dict[str, list[Fact]]):
        if _unsure(got[cheap]) > GATE_UNSURE:
            return [_copy(f) for f in got[strong]], (cheap, extra)
        return [_copy(f) for f in got[cheap]], (cheap,)

    return run


ROUTES = {  # fixed on 18 Dec results (h3/h4, tune), before any h5 page was read
    "tariff_ch": "app-table-vlmhead",
    "tariff_it": "app-table-vlmhead",
    "mandate": "app-table-vlmhead",
    "costs": "app-table",
    "expost": "app-table",
    "sp_kid": "app",
    "ikid": "app",
    "statement": "app",
}
# the same families under the names other page sets use
ROUTES |= {"tariff_eu": ROUTES["tariff_it"], "mandate_contract": ROUTES["mandate"]}
ROUTES |= {"cost_disclosure": ROUTES["costs"], "insurance": ROUTES["ikid"], "kid_priips": ROUTES["sp_kid"]}


def confirmed_union(first: str, extra: str, judge: str):
    """The first method's figures, plus the extra method's figures it missed that the judge also reads."""

    def run(_u: corpus.Unit, got: dict[str, list[Fact]]):
        out = [_copy(f) for f in got[first]]
        for f in got[extra]:
            if not any(_same(f, g) for g in got[first]) and any(_same(f, g) for g in got[judge]):
                out.append(_copy(f, "needs_review", "confirmed_extra"))
        return out, (first, extra, judge)

    return run


def route(_u: corpus.Unit, got: dict[str, list[Fact]]):
    pick = ROUTES.get(_u.family, "app")
    cost = ("app-table", "vlmhead-only") if pick == "app-table-vlmhead" else (pick,)
    return [_copy(f) for f in got[pick]], cost


# ---------------------------------------------------------------- the methods

_TABLE = {"PCE_TABLE_MODEL": "on"}
_VLMH = {"PCE_VLM_CONTEXT": "on", "PCE_VLM_CONTEXT_URL": VLM_URL}
# each VLM method keeps its own stored answers, so a later method never inherits an earlier one's model time
_VLM_DIR = str(ROOT / "var" / "factory" / "methods" / "vlm-context")

METHODS: dict[str, Method] = {
    m.name: m
    for m in (
        Method(
            "finder",
            "Geometry finder",
            "Reads the PDF text layer, takes every number that looks like a fee "
            "and builds its label from the words on the same row and the column header above (no document "
            "type rules).",
            _finder,
        ),
        Method(
            "finder-layout",
            "Finder + layout model",
            "Same as the finder, but a local layout model (Docling "
            "heron, 0.6 s a page) first draws the table boxes, so headers are searched only inside the "
            "table.",
            _finder_regions,
        ),
        Method(
            "app",
            "FeeLens app (rules)",
            "What the app does today: recognise the document type from its words, "
            "run that type's parser, run the finder for the rest, cross-check both, re-read each value's "
            "crop "
            "with OCR and flag doubtful figures.",
            _app,
        ),
        Method(
            "app-crops",
            "App + strict second reading",
            "The app, then a stricter check: every figure is re-read "
            "from its picture crop by a second OCR; any disagreement goes to a person.",
            _app_crops,
        ),
        Method(
            "app-table",
            "App + table model",
            "The app, plus Docling TableFormer, a local model that reads each "
            "table's grid (rows, columns, two-level headers); it can add header words to a label, never "
            "change a number.",
            _app,
            env=_TABLE,
        ),
        Method(
            "app-vlmhead",
            "App + local VLM headings",
            "The app, plus a local vision-language model (Qwen3-VL 4B "
            "on this machine) that looks at the table picture and says which texts are headings; geometry "
            "then attaches them to the numbers below.",
            _app,
            env={**_VLMH, "PCE_VLM_CONTEXT_DIR": _VLM_DIR + "-app"},
            serial=True,
        ),
        Method(
            "app-table-vlmhead",
            "App + table model + VLM headings",
            "Both context helpers: the table grid first, the vision model's headings second.",
            _app,
            env={**_TABLE, **_VLMH, "PCE_VLM_CONTEXT_DIR": _VLM_DIR + "-table"},
            serial=True,
        ),
        Method(
            "vlm-page",
            "Local VLM reads the page",
            "The local vision model reads the whole page picture and "
            "lists every fee with its label; each figure is then pinned to a number the page really prints "
            "(an invented or misplaced number is never accepted).",
            _vlm_page,
            serial=True,
        ),
        Method(
            "app-scan-rapidocr",
            "App on a scanned copy (RapidOCR)",
            "The page is printed and scanned "
            "(simulated), so there is no text layer: the app must OCR it with RapidOCR (PP-OCR models).",
            _app_on("scan"),
            env={"PCE_OCR_ENGINE": "rapidocr"},
        ),
        Method(
            "app-scan-tesseract",
            "App on a scanned copy (Tesseract)",
            "Same scanned copy read with Tesseract instead of RapidOCR.",
            _app_on("scan"),
            env={"PCE_OCR_ENGINE": "tesseract-ocr"},
        ),
        Method(
            "linker",
            "Learned header linker (lab)",
            "A small learned model (gradient boosting, trained on the "
            "tuning pages) scores every number-to-header pair on the page and keeps the best header for each "
            "number.",
            _lab("linker"),
            runtime=False,
        ),
        Method(
            "grid",
            "Grid reader (lab)",
            "Rebuilds each table as a grid from word positions only, then reads "
            "row label x column header for every number.",
            _lab("grid"),
            runtime=False,
        ),
        # hybrids: combinations of the stored outputs above
        Method(
            "app+vlm-union",
            "App, gaps filled by the VLM",
            "The app's figures, plus any figure only the local "
            "vision model found; those extra figures always go to a person.",
            parts=("app", "vlm-page"),
            combine=union("app", "vlm-page"),
        ),
        Method(
            "app+vlm-agree",
            "App confirmed by the VLM",
            "The app's figures, but a figure is accepted only "
            "when the vision model reads the same number at the same place; otherwise a person checks it.",
            parts=("app", "vlm-page"),
            combine=agree("app", "vlm-page"),
        ),
        Method(
            "table+vlm-gated",
            "Table model, VLM only on hard pages",
            "App + table model on every page; only "
            "when more than 30% of its figures are unsure does the page also get the VLM heading step "
            "(saves most of the VLM time).",
            parts=("app-table", "app-table-vlmhead"),
            combine=gate("app-table", "app-table-vlmhead", "vlmhead-only"),
        ),
        Method(
            "app+linker-agree",
            "App confirmed by the linker",
            "The app's figures, accepted only when the "
            "learned linker reads the same number at the same place.",
            parts=("app", "linker"),
            combine=agree("app", "linker"),
            runtime=False,
        ),
        Method(
            "vote3-rules",
            "Vote: app, table, linker",
            "Majority vote of three readers (app, app + table model, "
            "learned linker): a figure counts when two of three report it at the same spot.",
            parts=("app", "app-table", "linker"),
            combine=vote("app-table", "app", "linker"),
            runtime=False,
        ),
        Method(
            "vote4-all",
            "Vote: four readers incl. VLM",
            "Majority vote of app + table + VLM headings, app, "
            "learned linker and the VLM page reader; two of four must agree.",
            parts=("app-table-vlmhead", "app", "linker", "vlm-page"),
            combine=vote("app-table-vlmhead", "app", "linker", "vlm-page"),
            runtime=False,
        ),
        Method(
            "router",
            "Router by document type",
            "Recognise the document family, then use the method that won "
            "for that family on earlier sets (price lists: table + VLM headings; cost disclosures: table "
            "model; KIDs and statements: plain app).",
            parts=("app", "app-table", "app-table-vlmhead"),
            combine=route,
        ),
        Method(
            "best+vlm-union",
            "Best context + VLM gap filler",
            "App + table model + VLM headings, plus any figure only the VLM page reader found (for review).",
            parts=("app-table-vlmhead", "vlm-page"),
            combine=union("app-table-vlmhead", "vlm-page"),
        ),
        # ---- added 19 Dec after a state-of-the-art review: learned and wider ensembles (fusion.py)
        Method(
            "medoid-vote",
            "Vote of six readers, medoid label",
            "Six readers (app, app + table, linker, grid, finder, finder + layout); a "
            "figure counts when two agree, and the label kept is the one most like the others' labels.",
            parts=fusion.READERS,
            combine=fusion.medoid_vote,
            runtime=False,
        ),
        Method(
            "weighted-vote",
            "Weighted vote (learned weights)",
            "Same six readers, but each vote weighs how often that reader was right on "
            "the training set (h4) for this document family; label from the most trusted reader.",
            parts=fusion.READERS,
            combine=fusion.weighted_vote,
            runtime=False,
        ),
        Method(
            "fusion",
            "Learned fusion",
            "A small gradient-boosted model, trained on h4, looks at every candidate "
            "label (who proposed it, who agrees, how alike the labels are, number size, family) and keeps "
            "the most likely one.",
            parts=fusion.READERS,
            combine=fusion.fused(gated=False),
            runtime=False,
        ),
        Method(
            "fusion-gated",
            "Learned fusion + error budget",
            "Learned fusion, but a figure is accepted without a person only above a "
            "threshold set on h4 so that at most 3% of accepted figures are wrong (Learn-then-Test).",
            parts=fusion.READERS,
            combine=fusion.fused(gated=True),
            runtime=False,
        ),
        Method(
            "learned-router",
            "Learned router by family",
            "For each document family, use the single reader that found most on h4's "
            "pages of that family (a data-driven replacement for the hand-made router).",
            parts=fusion.READERS,
            combine=fusion.learned_route,
            runtime=False,
        ),
        Method(
            "knn-router",
            "Look-alike page router",
            "Compare where words and numbers sit on the page with every h4 page, take "
            "the three most alike, and use the reader that did best on them.",
            parts=fusion.READERS,
            combine=fusion.knn_route,
            runtime=False,
        ),
        Method(
            "cascade",
            "Cascade: linker, then table model",
            "Run the fast learned linker; only when many of its figures are unsure, "
            "also run the app + table model and use that instead.",
            parts=("linker", "app-table"),
            combine=gate("linker", "app-table", "app-table"),
            runtime=False,
        ),
        Method(
            "vote-indep",
            "Vote of independent readers",
            "Majority of three readers that share no code: app + table model, learned "
            "linker, grid reader (two of three at the same spot).",
            parts=("app-table", "linker", "grid"),
            combine=vote("app-table", "linker", "grid"),
            runtime=False,
        ),
        Method(
            "table+linker-gated",
            "Table model + confirmed linker extras",
            "App + table model, plus linker figures it missed when the grid reader "
            "confirms them (for review).",
            parts=("app-table", "linker", "grid"),
            combine=confirmed_union("app-table", "linker", "grid"),
            runtime=False,
        ),
        Method(
            "table+ocr-check",
            "Table model, cross-checked by OCR",
            "App + table model; a figure is accepted only where an OCR reading of the "
            "page image (RapidOCR) gives the same number at the same spot.",
            parts=("app-table", "app-scan-rapidocr"),
            combine=agree("app-table", "app-scan-rapidocr"),
        ),
        Method(
            "agent-review",
            "Multi-agent review",
            "Six readers propose, the learned fusion ranks, and on unsure figures the "
            "local language model (Qwen3-VL 4B, text only) picks the right label among the readers' "
            "candidates or none; it never writes a number.",
            _review(rag=False),
            serial=True,
            runtime=False,
            adds=fusion.READERS,
        ),
        Method(
            "agent-review-rag",
            "Multi-agent review + retrieval",
            "As multi-agent review, but the judge also sees the training set's labelled "
            "figures most similar to this page's rows (retrieval-augmented).",
            _review(rag=True),
            serial=True,
            runtime=False,
            adds=fusion.READERS,
        ),
    )
}
BASE_TIME_ONLY = {"vlmhead-only": ("app-table-vlmhead", "app-table")}  # extra time of a step = difference


# ---------------------------------------------------------------- running


CURRENT_SET = ""


def page_set(name: str) -> tuple[list[corpus.Unit], list[str]]:
    global CURRENT_SET
    CURRENT_SET = name
    if name in ("gold", "tune", "ocrbench"):
        return corpus.load(("digital",), name=name)
    folder = FRESH / name
    if not (folder / "pages.json").exists():
        raise SystemExit(f"unknown page set {name}: no {folder}/pages.json")
    corpus.GOLD, corpus.CACHE = folder, ROOT / "var" / "factory" / "pages"
    # a fresh set's PDFs sit in one folder; never search the network-mounted project folder page by page
    corpus.SOURCES = (Path(os.environ.get("PCE_FRESH_PDFS", folder / "pdf")),)
    return corpus.load(("digital",), name="gold")


def _store(set_name: str, method: str, unit: corpus.Unit) -> Path:
    return OUT / set_name / method / f"{unit.page_id}.json"


def _base_job(args: tuple[str, str, corpus.Unit]) -> tuple[str, str, float]:
    set_name, name, unit = args
    m = METHODS[name]
    path = _store(set_name, name, unit)
    if path.exists():
        return unit.page_id, "cached", 0.0
    for k in ("PCE_TABLE_MODEL", "PCE_VLM_CONTEXT", "PCE_VLM_CONTEXT_DIR", "PCE_OCR_ENGINE"):
        os.environ.pop(k, None)
    os.environ.update(m.env)
    t0 = time.perf_counter()
    try:
        facts = m.run(unit)
    except Skip as e:
        return unit.page_id, f"skip: {e}", 0.0
    except Exception as e:
        facts, err = [], f"crash: {type(e).__name__}: {str(e)[:120]}"
    else:
        err = ""
    secs = time.perf_counter() - t0
    secs += sum((_load(set_name, a, unit) or {"secs": 0})["secs"] for a in m.adds)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"secs": secs, "error": err, "facts": [f.model_dump(mode="json") for f in facts]})
    )
    return unit.page_id, err or "ok", secs


_LOADED: dict[tuple[Path, float], dict] = {}


def _load(set_name: str, name: str, unit: corpus.Unit) -> dict | None:
    """A stored output, parsed once per run: hundreds of combinations read the same few readers. Combiners
    copy a fact before changing it, so the cached facts are shared read-only."""
    path = _store(set_name, name, unit)
    if not path.exists():
        return None
    key = (path, path.stat().st_mtime)
    if key not in _LOADED:
        d = json.loads(path.read_text())
        d["facts"] = [Fact.model_validate(f) for f in d["facts"]]
        _LOADED[key] = d
    return dict(_LOADED[key])


def sample(units: list[corpus.Unit], n: int | None) -> list[corpus.Unit]:
    """A fixed random sample of pages (hash of the page id): a slow method's pages are not the easy ones."""
    if n is None or n >= len(units):
        return units
    return sorted(units, key=lambda u: hashlib.sha256(f"{SEED}:{u.page_id}".encode()).hexdigest())[:n]


def run_base(
    set_name: str, units: list[corpus.Unit], names: list[str], workers: int, slow_pages: int | None = None
) -> dict[str, list[str]]:
    notes: dict[str, list[str]] = {}
    for name in names:
        m = METHODS[name]
        jobs = [(set_name, name, u) for u in (sample(units, slow_pages) if m.serial else units)]
        n = 1 if m.serial else workers
        print(f"[{datetime.now(UTC):%H:%M:%S}] {name}: {len(jobs)} pages, {n} worker(s)", flush=True)
        if n == 1:
            res = [_base_job(j) for j in jobs]
        else:
            with ProcessPoolExecutor(n) as ex:
                res = list(ex.map(_base_job, jobs))
        notes[name] = [f"{p}: {s}" for p, s, _ in res if s not in ("ok", "cached")]
    return notes


def _hybrid(set_name: str, m: Method, unit: corpus.Unit) -> dict | None:
    got, secs = {}, {}
    for part in m.parts:
        d = _load(set_name, part, unit)
        if d is None:
            return None
        got[part], secs[part] = d["facts"], d["secs"]
    facts, cost = m.combine(unit, got)
    total = 0.0
    for c in cost:
        if c in BASE_TIME_ONLY:
            a, b = BASE_TIME_ONLY[c]
            total += max(
                0.0,
                (_load(set_name, a, unit) or {"secs": 0})["secs"]
                - (_load(set_name, b, unit) or {"secs": 0})["secs"],
            )
        else:
            total += secs.get(c, (_load(set_name, c, unit) or {"secs": 0})["secs"])
    return {"facts": facts, "secs": total, "error": ""}


def score(set_name: str, units: list[corpus.Unit], names: list[str]) -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {}
    for name in names:
        m = METHODS[name]
        out = []
        for u in units:
            try:
                d = _hybrid(set_name, m, u) if m.combine else _load(set_name, name, u)
            except fusion.NoModel as e:
                print(f"{name}: skipped ({e})")
                break
            if d is None:  # not run on this page (a slow method on a sample): scored on the pages it has
                continue
            r = score_unit(u.gold, d["facts"], _text_pages(u))
            r["strict"] = strict_correct(u, d["facts"])
            out.append(
                {
                    "page": u.page_id,
                    "doc": u.doc,
                    "family": u.family,
                    "secs": d["secs"],
                    "error": d["error"],
                    **r,
                }
            )
        if out:
            rows[name] = out
    return rows


def strict_correct(unit: corpus.Unit, facts: list[Fact]) -> int:
    """Found under the strict label rule: also half of the PREDICTED label's words must be in the gold label,
    so a method cannot score by writing long labels that happen to contain the gold words."""
    loose = score_mod.label_match

    def strict(gold, fact) -> bool:
        have, want = words(fact.get("label", "")), words(gold.label)
        return loose(gold, fact) and bool(have) and 2 * len(have & want) >= len(have)

    score_mod.label_match = strict
    try:
        return score_unit(unit.gold, facts, [])["correct"]
    finally:
        score_mod.label_match = loose


def summary(rows: list[dict]) -> dict:
    gold = sum(r["gold"] for r in rows)
    docs: dict[str, list[int]] = {}
    for r in rows:
        k = docs.setdefault(r["doc"], [0, 0])
        k[0] += r["correct"]
        k[1] += r["gold"]
    return {
        "found": sum(r["correct"] for r in rows) / gold if gold else 0.0,
        "strict": sum(r.get("strict", 0) for r in rows) / gold if gold else 0.0,
        "ci": cluster_bootstrap([tuple(v) for v in docs.values()]),
        "auto": sum(r["accepted_correct"] for r in rows) / gold if gold else 0.0,
        "sure_wrong": sum(r["accepted_wrong"] for r in rows),
        "accepted": sum(r["accepted"] for r in rows),
        "secs": sum(r["secs"] for r in rows) / max(len(rows), 1),
        "crashes": sum(1 for r in rows if r["error"].startswith("crash")),
        "pages98": sum(1 for r in rows if r["gold"] and r["correct"] >= 0.98 * r["gold"]),
        "pages": len(rows),
        "gold": gold,
    }


def versus(ref: list[dict], cand: list[dict]) -> dict:
    """Paired comparison on the pages both have (a sampled method is compared on its own pages)."""
    mine = {r["page"] for r in cand}
    ref = [r for r in ref if r["page"] in mine]
    clusters: dict[str, list[int]] = {}
    b = c = 0
    for x, y in zip(ref, cand, strict=True):
        k = clusters.setdefault(x["doc"], [0, 0, 0])
        k[0] += x["correct"]
        k[1] += y["correct"]
        k[2] += x["gold"]
        b += sum(1 for p, q in zip(x["hits"], y["hits"], strict=True) if q == "1" and p == "0")
        c += sum(1 for p, q in zip(x["hits"], y["hits"], strict=True) if p == "1" and q == "0")
    return {
        "diff": paired_bootstrap([tuple(v) for v in clusters.values()]),
        "p": mcnemar_exact(b, c),
        "gains": b,
        "losses": c,
    }


def oracle(rows: dict[str, list[dict]]) -> dict:
    """Best method per page: a ceiling for any router, not a method."""
    full = max(len(r) for r in rows.values())
    names = [n for n in rows if len(rows[n]) == full]  # methods run on every page
    best = [max((rows[n][i] for n in names), key=lambda r: r["correct"]) for i in range(full)]
    return summary(best)


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def report(set_name: str, rows: dict[str, list[dict]], notes: dict[str, list[str]]) -> str:
    sums = {n: summary(r) for n, r in rows.items()}
    ref = rows.get("app")
    first = max(sums.values(), key=lambda s: s["pages"], default={"pages": 0, "gold": 0})
    lines = [
        f"# Method factory on `{set_name}` ({datetime.now(UTC):%Y-%m-%d %H:%M} UTC)",
        "",
        f"{first['pages']} pages, {first['gold']} "
        "gold fee figures. Found = gold figure reported with the right number and a label that names it. "
        "95% interval resamples whole documents. Sure-but-wrong = a figure shown as accepted whose number "
        "is wrong for that label. Auto = found AND accepted without a person. vs app = paired difference "
        "on the same figures "
        "[95% interval], McNemar p.",
        "",
        "| # | Method | Found [95% CI] | Strict labels | Auto | Sure-but-wrong | s/page | Pages >=98% "
        "| vs app (same pages) | In app? |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    order = sorted(sums, key=lambda n: -sums[n]["found"])
    for i, n in enumerate(order, 1):
        s, m = sums[n], METHODS[n]
        ci = f"[{pct(s['ci'][0])}-{pct(s['ci'][1])}]" if s["ci"] else ""
        vs = ""
        if ref and n != "app":
            v = versus(ref, rows[n])
            d = v["diff"]
            vs = f"{100 * d[0]:+.1f} [{100 * d[1]:+.1f}, {100 * d[2]:+.1f}] p={v['p']:.3g}" if d else ""
        lines.append(
            f"| {i} | {m.title} | {pct(s['found'])} {ci} | {pct(s['strict'])} | {pct(s['auto'])} | "
            f"{s['sure_wrong']}/{s['accepted']} | "
            f"{s['secs']:.1f} | {s['pages98']}/{s['pages']} | {vs} | {'yes' if m.runtime else 'lab'} |"
        )
    if len(rows) > 1:
        o = oracle(rows)
        lines.append(
            f"| - | Ceiling: best method per page | {pct(o['found'])} | | | | | "
            f"{o['pages98']}/{o['pages']} | | no |"
        )
    fams = sorted({r["family"] for r in next(iter(rows.values()))}) if rows else []
    lines += [
        "",
        "## Found by document family",
        "",
        "| Method | " + " | ".join(fams) + " |",
        "|---|" + "---|" * len(fams),
    ]
    for n in order:
        cells = []
        for f in fams:
            rs = [r for r in rows[n] if r["family"] == f]
            g = sum(r["gold"] for r in rs)
            cells.append(f"{pct(sum(r['correct'] for r in rs) / g) if g else '-'} ({g})")
        lines.append(f"| {METHODS[n].title} | " + " | ".join(cells) + " |")
    lines += ["", "## What each method does", ""]
    lines += [f"- **{METHODS[n].title}** (`{n}`): {METHODS[n].how}" for n in METHODS]
    skipped = {n: v for n, v in notes.items() if v}
    if skipped:
        lines += ["", "## Skipped or crashed pages", ""]
        for n, v in skipped.items():
            lines.append(f"- `{n}`: {len(v)} page(s), e.g. {v[0]}")
    return "\n".join(lines) + "\n"


def run_set(
    set_name: str, names: list[str], workers: int, slow_pages: int | None, score_only: bool
) -> dict[str, list[dict]]:
    """Run what is missing, score, write the set's report and its run-once record."""
    units, skipped = page_set(set_name)
    needed = []
    for n in names:
        for p in (*METHODS[n].adds, *(METHODS[n].parts or (n,))):
            if p not in needed and not METHODS[p].combine:
                needed.append(p)
    notes = {} if score_only else run_base(set_name, units, needed, workers, slow_pages)
    rows = score(set_name, units, names)
    stamp = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    out = ROOT / "artifacts" / "methods" / set_name / stamp
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(report(set_name, rows, notes))
    (out / "rows.json").write_text(json.dumps(rows))
    if (FRESH / set_name).exists():
        with (FRESH / set_name / "runs.jsonl").open("a") as fh:
            fh.write(
                json.dumps(
                    {
                        "at": stamp,
                        "methods": sorted(rows),
                        "found": {n: round(summary(r)["found"], 4) for n, r in rows.items()},
                    }
                )
                + "\n"
            )
    print(report(set_name, rows, notes))
    print(f"skipped pages: {skipped}" if skipped else "", f"report: {out / 'report.md'}")
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", default="h5")
    ap.add_argument("--methods", default="all", help="comma list, or all")
    ap.add_argument("--workers", type=int, default=max(1, min(4, os.cpu_count() or 1)))
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--score-only", action="store_true", help="score stored outputs, run nothing")
    ap.add_argument(
        "--slow-pages", type=int, help="local-VLM methods run on a fixed random sample of N pages"
    )
    a = ap.parse_args(argv)
    if a.list:
        for m in METHODS.values():
            print(f"{m.name:22} {m.title}: {m.how}")
        return 0
    names = list(METHODS) if a.methods == "all" else a.methods.split(",")
    run_set(a.set, names, a.workers, a.slow_pages, a.score_only)
    return 0


if __name__ == "__main__":
    sys.exit(main())
