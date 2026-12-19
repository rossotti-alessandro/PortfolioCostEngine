"""The steps a fee-extraction pipeline is built from, one registry per stage.

A pipeline is one choice per stage:

    reader    how the page becomes positioned text      text | tesseract | rapidocr (auto: the app's choice)
    locator   which numbers are fees, with what label   line | finder | finder-nocontext | hosted
                                                        | local:<model> | api:<model> | production
    checker   which values a person must confirm        none | rules | second:<reader> | crops | builtin
    reviewer  a second model that must agree           none | hosted-agree | local:<model>-agree
                                                        | api:<model>-agree | routed:<source>

To add a step, write one function and register it in the stage's dict; the grid picks it up. Rules a step
must keep: it may flag a value for review or drop a candidate, never invent or change a number; a missing
value stays missing.

"hosted" steps use answers a hosted vision model gave on 13 Nov 2026 to PUBLIC benchmark pages (stored files,
no new call). They refuse any page without a stored answer, so client documents can never reach them.
"local:<model>" steps use answers an open-weight vision model gave on this machine (``local_vlm``, SC-17.19),
stored per unit under var/factory/stored/local/<model>/; a unit without a stored answer is skipped.
"api:<model>" steps use answers a hosted model gave to PUBLIC pages through ``model_run`` (SC-21.2),
stored the same way under var/factory/stored/api/<model>/; they exist only for pages that were sent.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from unittest import mock

import pdfplumber

from ...ai import router
from ...extraction import finder, layout, verify
from ...extraction.layout import Cell, Line, PageInfo
from ...extraction.models import Evidence, Fact, Review
from ...extraction.numbers import find_numbers
from ...extraction.parsers import classify, extract
from ..realistic.universe import ROOT
from .corpus import IMAGE_ONLY, Unit

READS = ROOT / "var" / "factory" / "reads"
HOSTED_DIR = ROOT / "var" / "factory" / "stored" / "hosted"
LOCAL_DIR = ROOT / "var" / "factory" / "stored" / "local"
API_DIR = ROOT / "var" / "factory" / "stored" / "api"
API_DIR = ROOT / "var" / "factory" / "stored" / "api"
# Same kinds as the protocol (gold.FEE_KINDS) plus finder mentions: a bank's reported ex-post figure is a fee
# figure the app reads and shows (SC-17.17).
FEE_KINDS = {"fee_observed", "fee_rule", "product_cost", "cash_debit", "reported", "fee_mention"}


@dataclass(frozen=True)
class Pipeline:
    reader: str
    locator: str
    checker: str
    reviewer: str = "none"

    @property
    def name(self) -> str:
        if self.locator == "production":
            tail = "" if self.reviewer == "none" else f" › {self.reviewer}"
            return f"app (production extract){tail}"
        return f"{self.reader} › {self.locator} › {self.checker} › {self.reviewer}"

    @property
    def stages(self) -> dict[str, str]:
        return {
            "reader": self.reader,
            "locator": self.locator,
            "checker": self.checker,
            "reviewer": self.reviewer,
        }


# ---------- readers: (unit) -> pages ----------

_TESS_LOCK = threading.Lock()


def _render_ocr(pdf: Path, engine: str) -> list[PageInfo]:
    doc = layout.open_pdfium(str(pdf))
    pages = []
    with pdfplumber.open(pdf) as pl:
        for i, page in enumerate(pl.pages):
            if engine == "rapidocr":
                lines = layout._rapid_lines(doc, i, i + 1)
            else:  # the production Tesseract path, chosen even where RapidOCR is installed
                with _TESS_LOCK, mock.patch.object(layout, "ocr_engine", return_value="tesseract-ocr"):
                    lines = layout._ocr_lines(doc, i, i + 1, "eng+ita+deu+fra")
            pages.append(PageInfo(i + 1, float(page.width), float(page.height), engine, lines))
    return pages


def read_text(unit: Unit) -> list[PageInfo]:
    """The PDF text layer only (pdfplumber), as the app reads born-digital pages."""
    with pdfplumber.open(unit.pdf) as pl:
        return [
            PageInfo(
                i + 1, float(p.width), float(p.height), "pdfplumber-text", layout._digital_lines(p, i + 1)
            )
            for i, p in enumerate(pl.pages)
        ]


READERS: dict[str, Callable[[Unit], list[PageInfo]]] = {
    "text": read_text,
    "tesseract": lambda u: _render_ocr(u.pdf, "tesseract"),
    "rapidocr": lambda u: _render_ocr(u.pdf, "rapidocr"),
}


def production_reader(unit: Unit) -> str:
    """What ``layout.read_pdf`` does on this machine: the text layer, else the installed OCR engine."""
    if unit.condition not in IMAGE_ONLY:
        return "text"
    return "rapidocr" if layout.ocr_engine() == "rapidocr" else "tesseract"


def _to_json(pages: list[PageInfo]) -> list[dict]:
    return [asdict(p) for p in pages]


def _from_json(rows: list[dict]) -> list[PageInfo]:
    return [
        PageInfo(
            r["number"],
            r["width"],
            r["height"],
            r["engine"],
            [
                Line(
                    ln["page"],
                    [
                        Cell(c["text"], tuple(c["bbox"]), [(o, tuple(b)) for o, b in c["words"]])
                        for c in ln["cells"]
                    ],
                    ln["engine"],
                    ln["confidence"],
                )
                for ln in r["lines"]
            ],
        )
        for r in rows
    ]


def read(unit: Unit, reader: str) -> tuple[list[PageInfo], float]:
    """A reader's pages for a unit, cached on disk (OCR is the slow step; every other stage reuses it)."""
    path = READS / reader / f"{unit.key}.json"
    if path.exists():
        d = json.loads(path.read_text(encoding="utf-8"))
        return _from_json(d["pages"]), d["seconds"]
    t0 = time.perf_counter()
    pages = READERS[reader](unit)
    secs = time.perf_counter() - t0
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"seconds": secs, "pages": _to_json(pages)}), encoding="utf-8")
    return pages, secs


def printed_values(pages: list[PageInfo]) -> set[Decimal]:
    """Magnitudes of every number a reader produced (for "was the figure read at all?")."""
    out = set()
    for pg in pages:
        for ln in pg.lines:
            for n in find_numbers(ln.text):
                out.add(abs(n.value))
            for m in re.finditer(r"(?<![\d.,])\d+(?![\d.,])", ln.text):
                out.add(Decimal(m.group()))
    return out


# ---------- locators: (unit, pages) -> facts ----------


def _fact(label: str, n, bbox, snippet: str, line: Line | None, extra: dict | None = None) -> Fact:
    field = "rate_pct" if n.unit == "%" else ("rate_bp" if n.unit == "bp" else "amount")
    return Fact(
        key=f"{label[:40]}:{n.text}:{bbox[1] if bbox else ''}",
        kind="fee_mention",
        field=field,
        label=label[:200],
        value=str(n.value),
        currency=n.currency,
        extra=extra or {},
        evidence=Evidence(
            page=1,
            bbox=[round(x, 2) for x in bbox] if bbox else None,
            snippet=snippet[:300],
            engine=line.engine if line else "",
            confidence=line.confidence if line else 1.0,
            region="table" if line and len(line.cells) >= 2 else "text",
        ),
    )


def locate_line(unit: Unit, pages: list[PageInfo]) -> list[Fact]:
    """The simplest rule: every rate or amount on a line that holds a fee word (no layout, no context)."""
    out = []
    for pg in pages:
        for ln in pg.lines:
            if not finder.FEE_WORDS.search(ln.text) or finder.NOT_FEE.search(ln.text):
                continue
            for c in ln.cells:
                for n in find_numbers(c.text):
                    if finder._accepted(n, c.text[: n.start]):
                        out.append(_fact(ln.text, n, finder._num_bbox(c, n), ln.text, ln))
    return out


def locate_finder(unit: Unit, pages: list[PageInfo]) -> list[Fact]:
    """The app's layout-aware finder: row label, label above, column header and section heading (parent
    context) decide which numbers are fees and what they are called."""
    return finder.find_fees(pages)


def locate_finder_nocontext(unit: Unit, pages: list[PageInfo]) -> list[Fact]:
    """Ablation: the finder without parent context. Only values whose own row names a fee, labelled by
    that row alone (no column header, no section heading)."""
    out = []
    for f in finder.find_fees(pages):
        if f.extra.get("fee_context") != "label":
            continue
        row = f.label.split(" › ")[-1].split(" | ")[0]
        out.append(
            f.model_copy(update={"label": row, "evidence": f.evidence.model_copy(update={"snippet": row})})
        )
    return out


def hosted_answers(page_id: str) -> list[dict] | None:
    """Stored hosted-model answers for a PUBLIC benchmark page, or None (then hosted steps cannot run)."""
    answers: dict[str, list[dict]] = {}
    for f in sorted(HOSTED_DIR.glob("*.json")):
        answers.update(json.loads(f.read_text(encoding="utf-8")))
    return answers.get(page_id)


def _words(s: str) -> set[str]:
    return set(re.findall(r"[a-zà-ÿ]{3,}", s.lower()))


def local_models(base: Path = LOCAL_DIR) -> list[str]:
    """Models with stored answers under ``base`` (one folder each)."""
    return sorted(d.name for d in base.glob("*") if d.is_dir()) if base.exists() else []


def local_answers(model: str, unit: Unit, base: Path = LOCAL_DIR) -> list[dict] | None:
    """A model's stored answers on one unit (page and condition), or None when it was not run."""
    path = base / model / f"{unit.key}.json"
    return json.loads(path.read_text(encoding="utf-8"))["answers"] if path.exists() else None


def _model_answers(source: str, unit: Unit) -> list[dict] | None:
    if source == "hosted":
        return hosted_answers(unit.page_id)
    kind, model = source.split(":", 1)
    return local_answers(model, unit, API_DIR if kind == "api" else LOCAL_DIR)


MODEL_SOURCES = (
    *(f"local:{m}" for m in local_models()),
    *(f"api:{m}" for m in local_models(API_DIR)),
)


def locate_hosted(unit: Unit, pages: list[PageInfo]) -> list[Fact]:
    return pin_answers(hosted_answers(unit.page_id) or [], pages)


def locate_model(source: str) -> Callable[[Unit, list[PageInfo]], list[Fact]]:
    return lambda unit, pages: pin_answers(_model_answers(source, unit) or [], pages)


def pin_answers(answers: list[dict], pages: list[PageInfo]) -> list[Fact]:
    """A model's figures, each pinned to a printed number on the page (no box, no trust): a
    figure the reader cannot find on the page is kept for review without a box, never accepted."""
    cands = []
    lines = [ln for pg in pages for ln in pg.lines]
    for i, ln in enumerate(lines):
        ctx = _words(" ".join(x.text for x in lines[max(0, i - 6) : i + 1]))
        for c in ln.cells:
            for n in find_numbers(c.text):
                cands.append((abs(n.value), finder._num_bbox(c, n), ctx, _words(ln.text), ln))
    out = []
    for a in answers:
        nums = find_numbers(a["value"])
        if not nums:
            m = re.search(r"\d+", a["value"])
            if not m:
                continue
            nums = find_numbers(m.group() + " CHF")  # a bare "0" is still a printed figure
            if not nums:
                continue
        n = nums[0]
        want = _words(a["label"])
        hits = [c for c in cands if c[0] == abs(n.value)]
        score = lambda c, want=want: len(c[2] & want) + 2 * len(c[3] & want)  # noqa: E731
        best = max(hits, key=score) if hits else None
        ambiguous = (
            best is not None and sum(1 for h in hits if score(h) == score(best) and h[1] != best[1]) > 0
        )
        f = _fact(a["label"], n, best[1] if best else None, a["label"], best[4] if best else None)
        f.extra = {"pinned": best is not None, "ambiguous": ambiguous}
        out.append(f)
    return out


def locate_production(unit: Unit, pages: list[PageInfo]) -> list[Fact]:
    """The whole app extraction (``parsers.extract``): type parsers, finder, checks. Reads the PDF itself."""
    res, _ = extract(unit.pdf.name, unit.pdf.read_bytes())
    return [f for f in res.facts if f.kind in FEE_KINDS and f.value is not None]


LOCATORS: dict[str, Callable[[Unit, list[PageInfo]], list[Fact]]] = {
    "line": locate_line,
    "finder": locate_finder,
    "finder-nocontext": locate_finder_nocontext,
    "hosted": locate_hosted,
    "production": locate_production,
    **{s: locate_model(s) for s in MODEL_SOURCES},
}


# ---------- checkers: decide what a person must confirm ----------


def _accept_all(facts: list[Fact]) -> None:
    for f in facts:
        f.review = Review(status="accepted")


def check(name: str, unit: Unit, facts: list[Fact], pages: list[PageInfo]) -> None:
    if name == "builtin":  # production already attached its own reviews
        return
    if name == "none":
        _accept_all(facts)
    elif name == "rules":
        verify.verify(facts, pages, None)
    elif name.startswith("second:"):
        other, _ = read(unit, name.split(":", 1)[1])
        verify.verify(facts, pages, other)
    elif name == "crops":
        verify.verify(facts, pages, verify.second_reading(unit.pdf.read_bytes(), facts))
    else:
        raise ValueError(f"unknown checker {name!r}")
    for f in facts:  # a hosted figure that could not be pinned to the page is never accepted
        if f.extra.get("pinned") is False or f.extra.get("ambiguous"):
            f.review = Review(status="needs_review", reasons=["not_pinned_to_page"])


CHECKERS = ("none", "rules", "second:tesseract", "second:rapidocr", "second:text", "crops", "builtin")


# ---------- reviewers: a second, independent model ----------


def review(name: str, unit: Unit, facts: list[Fact], pages: list[PageInfo]) -> list[Fact]:
    if name == "none":
        return facts
    if name not in REVIEWERS:
        raise ValueError(f"unknown reviewer {name!r}")
    if name.startswith("routed:"):  # SC-21.3: the second model only where the app's own read looks weak
        if router.route(pages, facts, classify(pages).doc_type.value).level == "easy":
            return facts
        name = name.removeprefix("routed:") + "-agree"
    model = pin_answers(_model_answers(name.removesuffix("-agree"), unit) or [], pages)
    used: set[int] = set()
    for f in facts:
        v = abs(Decimal(f.value)) if f.value is not None else None
        j = next(
            (
                j
                for j, m in enumerate(model)
                if j not in used
                and v is not None
                and abs(Decimal(m.value)) == v
                and (
                    len(_words(m.label) & _words(f"{f.label} {f.evidence.snippet}")) * 2
                    >= max(len(_words(m.label)), 1)
                    or (m.evidence.bbox and f.evidence.bbox and _close(m.evidence.bbox, f.evidence.bbox))
                )
            ),
            None,
        )
        if j is None:
            if f.review is None or f.review.status == "accepted":
                f.review = Review(status="needs_review", reasons=["second_model_disagrees"])
        else:
            used.add(j)
    # figures only the second model saw are offered for review, never accepted
    extra = [m for j, m in enumerate(model) if j not in used]
    for m in extra:
        m.review = Review(status="needs_review", reasons=["only_second_model"])
    return facts + extra


def _close(a: list[float], b: list[float]) -> bool:
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    return a[0] - 3 <= cx <= a[2] + 3 and a[1] - 3 <= cy <= a[3] + 3


REVIEWERS = (
    "none",
    "hosted-agree",
    *(f"{s}-agree" for s in MODEL_SOURCES),
    *(f"routed:{s}" for s in MODEL_SOURCES),
)


# ---------- which combinations make sense ----------


def valid(p: Pipeline, unit: Unit) -> str | None:
    """None when the pipeline can run on the unit, else the reason it cannot (reported, not scored)."""
    image = unit.condition in IMAGE_ONLY
    if p.reader == "text" and image:
        return "no text layer on an image copy"
    if (p.locator == "production") != (p.checker == "builtin"):
        return "the app pipeline brings its own checks (and only it)"
    if p.locator == "production" and p.reader != "auto":
        return "the app pipeline reads the PDF itself"
    if p.checker.startswith("second:"):
        other = p.checker.split(":", 1)[1]
        if other == p.reader or (other == "text" and image):
            return "second reader must differ from the first and be able to read the copy"
    models = {
        x
        for x in (p.locator, p.reviewer.removesuffix("-agree").removeprefix("routed:"))
        if x == "hosted" or x.startswith(("local:", "api:"))
    }
    if p.locator in models and p.reviewer == f"{p.locator}-agree":
        return "a model cannot confirm itself"
    if "hosted" in models and (unit.condition != "digital" or hosted_answers(unit.page_id) is None):
        return "hosted answers exist only for clean public pages (13 Nov test)"
    if any(m != "hosted" and _model_answers(m, unit) is None for m in models):
        return "no stored model answer for this unit"
    return None


def run(p: Pipeline, unit: Unit) -> tuple[list[Fact], float, list[PageInfo]]:
    """Facts with reviews, seconds spent (reader time included) and the reader's pages."""
    reader = production_reader(unit) if p.reader == "auto" else p.reader
    pages, read_secs = read(unit, reader)
    t0 = time.perf_counter()
    facts = LOCATORS[p.locator](unit, pages)
    check(p.checker, unit, facts, pages)
    facts = review(p.reviewer, unit, facts, pages)
    secs = time.perf_counter() - t0
    if p.locator == "production":
        read_secs = 0.0  # extract() read the PDF itself; its time is already in secs
    return facts, read_secs + secs, pages
