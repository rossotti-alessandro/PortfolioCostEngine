"""Page layout reading: born-digital text with geometry, OCR fallback for scans.

Output is a list of ``Line`` objects per page, each made of ``Cell`` spans with a
bounding box in PDF points, origin top-left (the coordinate system pdf.js uses
after viewport scaling). Rotated text (watermarks, side notes) is ignored.

Scanned pages are OCR'd on a small thread pool (SC-5.11): Tesseract runs as a subprocess, so threads
overlap without the GIL; pdfium rendering is not thread safe and is serialised by a lock.

When the optional ``rapidocr`` extra is installed, scans are read with RapidOCR (PP-OCR models as ONNX,
bundled in the wheel, CPU, no network) instead of Tesseract: on the ocrbench scan pages it found 70% of the
printed fees against 53%, with fewer misreads (SC-5.22, ADR 0003).
"""

from __future__ import annotations

import importlib.util
import io
import logging
import os
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

import pdfplumber
import pypdfium2
from pdfminer.pdftypes import resolve1
from pdfminer.psexceptions import PSException
from pdfminer.psparser import LIT, PSLiteral
from pdfminer.utils import decode_text

OCR_DPI = 300
OCR_PAGE_TIMEOUT_S = float(os.environ.get("PCE_OCR_PAGE_TIMEOUT_S", "120"))  # SC-11.21
log = logging.getLogger(__name__)
MIN_TEXT_CHARS = 25  # below this a page is treated as scanned
MAX_OCR_WORKERS = 4  # each worker holds one ~26 MB page image plus a Tesseract process
CGROUP_CPU_MAX = Path("/sys/fs/cgroup/cpu.max")
# cgroup v1 hosts (older Docker, some VMs) keep the quota and the memory limit in other files.
CGROUP_V1_QUOTA = Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
CGROUP_V1_PERIOD = Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
CGROUP_MEMORY = (Path("/sys/fs/cgroup/memory.max"), Path("/sys/fs/cgroup/memory/memory.limit_in_bytes"))
# Measured 2026-12-06 in the Docker image: the app idles at ~250 MB; each extra parallel document adds a
# ~280 MB Python worker and a ~170 MB Tesseract process, not all at their peak together.
BASE_MB, PER_WORKER_MB = 250, 300
# Measured 2026-12-12 (SC-5.26): reading one A4 scan with RapidOCR peaks ~420 MB above Tesseract in the
# same process (its text detector runs on the whole page). A 512 MB box gets OOM-killed, so it reads with
# Tesseract; RapidOCR needs a limit of at least BASE_MB + PER_WORKER_MB + RAPID_EXTRA_MB.
RAPID_EXTRA_MB = 450
_PDFIUM_LOCK = threading.Lock()
# Tesseract processes running at once in this process, or across document workers (SC-5.20): a worker
# process gets one shared semaphore from documents.py, so OCR never runs more processes than cores.
_OCR_SLOTS: threading.BoundedSemaphore | None = None
# Page readers for scans; anything that asks "was this page OCR'd?" checks membership here.
OCR_ENGINES = ("tesseract-ocr", "rapidocr")
_RAPID = None
_RAPID_LOCK = threading.Lock()


def use_ocr_slots(slots: threading.BoundedSemaphore) -> None:
    global _OCR_SLOTS
    _OCR_SLOTS = slots


def ocr_slot() -> threading.BoundedSemaphore:
    """Hold one while a page image is rendered for and read by Tesseract."""
    global _OCR_SLOTS
    if _OCR_SLOTS is None:
        _OCR_SLOTS = threading.BoundedSemaphore(ocr_workers())
    return _OCR_SLOTS


def ocr_workers() -> int:
    """Pages OCR'd at once: ``PCE_OCR_WORKERS``, else the CPU quota this process really has.

    Linux reports the CPUs this process may use via ``os.sched_getaffinity``. macOS has no
    affinity API, so the fallback is ``os.cpu_count()``. A container quota (Render free: 0.15 CPU)
    is in cgroup ``cpu.max`` (v1: ``cpu.cfs_quota_us``). Oversubscribing a fractional CPU only adds memory,
    so the floor is used. The container's memory limit caps it too: a 512 MB box reads one document at a time.
    """
    env = os.environ.get("PCE_OCR_WORKERS")
    if env:
        return max(1, int(env))
    getaffinity = getattr(os, "sched_getaffinity", None)
    cpus = len(getaffinity(0)) if getaffinity is not None else (os.cpu_count() or 1)
    quota = _cpu_quota()
    if quota is not None:
        cpus = min(cpus, int(quota))
    mem = _memory_limit_mb()
    if mem is not None:
        per_worker = PER_WORKER_MB + (RAPID_EXTRA_MB if ocr_engine() == "rapidocr" else 0)
        cpus = min(cpus, (mem - BASE_MB) // per_worker)
    return max(1, min(cpus, MAX_OCR_WORKERS))


def _cpu_quota() -> float | None:
    """CPUs the container may use (cgroup v2, else v1), or None when there is no quota."""
    try:
        quota, period = CGROUP_CPU_MAX.read_text().split()
        return None if quota == "max" else int(quota) / int(period)
    except (OSError, ValueError):
        pass
    try:
        quota_us = int(CGROUP_V1_QUOTA.read_text())
        return None if quota_us <= 0 else quota_us / int(CGROUP_V1_PERIOD.read_text())
    except (OSError, ValueError):
        return None


def _memory_limit_mb() -> int | None:
    """The container's memory limit in MB, or None when unlimited. Parallel OCR past it gets OOM-killed."""
    for path in CGROUP_MEMORY:
        try:
            raw = path.read_text().strip()
        except OSError:
            continue
        if raw.isdigit() and int(raw) < 1 << 50:  # v1 writes a huge number for "no limit", v2 writes "max"
            return int(raw) // (1 << 20)
        return None
    return None


Box = tuple[float, float, float, float]


@dataclass
class Cell:
    text: str
    bbox: tuple[float, float, float, float]
    # word boxes inside the cell (start offset in text, box), when the reader gives them: lets a number
    # inside a longer cell get its own exact box instead of an estimate
    words: list[tuple[int, tuple[float, float, float, float]]] = field(default_factory=list)
    # font size in points and weight, from the text layer; OCR gives none (0.0, False), so readers of
    # structure fall back to the box height (structure.py)
    size: float = 0.0
    bold: bool = False


_BOLD_FONT = re.compile(r"bold|black|heavy|semibold|demi|,b\b|-b\b", re.I)


def _font(chars: list[dict]) -> tuple[float, bool]:
    """Median char size and whether most chars use a bold face (font name, as PDFs rarely flag weight)."""
    sizes = sorted(round(float(ch.get("size", 0.0)), 1) for ch in chars)
    bold = sum(1 for ch in chars if _BOLD_FONT.search(ch.get("fontname", ""))) * 2 > len(chars)
    return (sizes[len(sizes) // 2] if sizes else 0.0), bold


@dataclass
class Line:
    page: int  # 1-based
    cells: list[Cell]
    engine: str  # "pdfplumber-text" or one of OCR_ENGINES
    confidence: float = 1.0

    @property
    def text(self) -> str:
        return " ".join(c.text for c in self.cells)

    @property
    def bbox(self) -> tuple[float, float, float, float]:
        xs0, ys0, xs1, ys1 = zip(*(c.bbox for c in self.cells), strict=True)
        return (min(xs0), min(ys0), max(xs1), max(ys1))

    def bbox_of(self, cells: list[Cell]) -> tuple[float, float, float, float]:
        xs0, ys0, xs1, ys1 = zip(*(c.bbox for c in cells), strict=True)
        return (min(xs0), min(ys0), max(xs1), max(ys1))


@dataclass
class PageInfo:
    number: int
    width: float
    height: float
    engine: str
    lines: list[Line] = field(default_factory=list)
    # box and cells of each table drawn with ruling lines (text-layer pages), for ruled.py
    drawn: list[tuple[Box, list[Box]]] = field(default_factory=list)
    mark: str | None = None  # the decimal mark of the document, for a page whose figures do not show it


_MARKER_RUN = re.compile(r"\d{1,2}")


def _footnote_chars(chars: list[dict]) -> set[int]:
    """Raised, smaller digits glued to the text before them ("CHF 100,000³", "DEPOSITS³"): the text layer
    prints "100,0003", which would read as 100.0003. Returns their positions in ``chars``. A raised run
    is dropped only when it is one or two digits: a chart label such as "14,5" stays."""

    def raised(c: dict, base: dict, prev: dict) -> bool:
        return (
            c["size"] <= 0.75 * base["size"]
            and c["bottom"] < base["bottom"] - 1
            and c["top"] > base["top"] - base["size"]
            and -0.5 <= c["x0"] - prev["x1"] < 1.5
        )

    drop: set[int] = set()
    i = 1
    while i < len(chars):
        base, j = chars[i - 1], i
        while j < len(chars) and raised(chars[j], base, chars[j - 1]):
            j += 1
        run = "".join(c["text"] for c in chars[i:j])
        if _MARKER_RUN.fullmatch(run):
            drop.update(range(i, j))
        i = max(j, i + 1)
    return drop


def _overlaid_blanks(chars: list[dict]) -> set[int]:
    """Blanks drawn on top of a glyph: padding, not a word break. Spreadsheet exports print a right-aligned
    cell as its digits plus a run of blanks placed from the cell's left edge, so the last blank lands on
    the first digit and the text layer reads "1 3" for 13. Returns the ``id`` of each such blank."""
    inked: dict[int, list[tuple[float, float]]] = {}
    for ch in chars:
        if not ch["text"].isspace():
            inked.setdefault(round(ch["top"]), []).append((ch["x0"], ch["x1"]))
    out: set[int] = set()
    for ch in chars:
        if ch["text"].isspace() and ch["x1"] > ch["x0"]:
            mid, row = (ch["x0"] + ch["x1"]) / 2, round(ch["top"])
            if any(x0 <= mid <= x1 for dy in (-1, 0, 1) for x0, x1 in inked.get(row + dy, ())):
                out.add(id(ch))
    return out


def open_pdfium(data: bytes | str | Path) -> pypdfium2.PdfDocument:
    """A PDF for rendering page images with filled form fields drawn: pdfium paints widget values only
    after the form environment is set up, and that must happen before any page is loaded (SC-5.42)."""
    pdf = pypdfium2.PdfDocument(data)
    if pdf.get_formtype():
        pdf.init_forms()
    return pdf


def open_plumber(source: bytes | str | Path, **options: bool) -> pdfplumber.PDF:
    """A PDF for reading text and lines, in the coordinates of the page as it is shown: from the top left
    corner of its crop box, like the pictures pdfium and PDF.js draw. pdfplumber counts from the media box,
    so on a cropped page every box would sit beside its figure (SC-5.65)."""
    pdf = pdfplumber.open(io.BytesIO(source) if isinstance(source, bytes) else source, **options)
    for page in pdf.pages:
        media, crop = (_sorted_box(b) for b in (page.page_obj.mediabox, page.page_obj.cropbox))
        shown = (*map(max, media[:2], crop[:2]), *map(min, media[2:], crop[2:]))
        w, h = shown[2] - shown[0], shown[3] - shown[1]
        if w <= 0 or h <= 0:
            continue  # a crop box beside the page: viewers show the media box
        if shown == media and media[:2] == (0, 0):
            continue
        page.page_obj.mediabox = shown  # the origin pdfminer counts from
        size = (h, w) if page.rotation in (90, 270) else (w, h)
        page.mediabox = page.cropbox = page.bbox = (0, 0, *size)
    return pdf


def _sorted_box(box) -> tuple[float, float, float, float]:
    x0, y0, x1, y1 = (float(v) for v in box)
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def _inherited(field: dict, key: str) -> object:
    """A form field attribute, looked up through /Parent as the PDF spec lets fields inherit it."""
    for _ in range(8):
        if key in field:
            return resolve1(field[key])
        field = resolve1(field.get("Parent")) or {}
    return None


_FIELD_KEYS = ("Rect", "F", "Ff", "V", "Parent")


def _form_cells(page: pdfplumber.page.Page) -> list[Cell]:
    """Filled text and choice fields of a PDF form as cells at the field's box (SC-5.42).

    Reports built on a form template print every figure in a field: the value lives in the widget
    annotation (/V), not in the page content, so the text layer shows a table with empty cells. Hidden
    and password fields are skipped, and so is a field whose box already holds printed text (a
    flattened form keeps both, and the value must not be read twice).
    """
    cells = []
    try:
        notes = [resolve1(note) for note in resolve1(page.page_obj.annots) or []]
        # pdfplumber follows every reference of a note, and those of a signature lead through the whole file
        # and back (SC-5.107): it gets the filled fields only, and of them what is read below.
        page.page_obj.annots = [
            {**{k: d[k] for k in _FIELD_KEYS if k in d}, "Type": LIT("Annot")}
            for d in notes
            if isinstance(d, dict)
            and str(resolve1(d.get("Subtype"))) == "/'Widget'"
            and str(_inherited(d, "FT")) in ("/'Tx'", "/'Ch'")
        ]
        fields = page.annots
    except PSException:  # one damaged note: the page itself can still be read (SC-5.100)
        return []
    for a in fields:
        d = a["data"]
        flags, field_flags = int(resolve1(d.get("F")) or 0), int(_inherited(d, "Ff") or 0)
        if flags & 0b10 or flags & 0b100000 or field_flags & (1 << 13):  # hidden, no view, password
            continue
        value = _inherited(d, "V")
        if isinstance(value, PSLiteral):
            value = value.name
        if isinstance(value, bytes):
            value = decode_text(value)
        text = " ".join(value.split()) if isinstance(value, str) else ""
        # pdfplumber gives a field's box from the page's zero point, not from the corner of the shown page
        dx, dy = (0.0, 0.0) if page.rotation else _sorted_box(page.page_obj.mediabox)[:2]
        box = (float(a["x0"]) - dx, float(a["top"]) + dy, float(a["x1"]) - dx, float(a["bottom"]) + dy)
        if not text or box[2] <= box[0] or box[3] <= box[1]:
            continue
        if any(
            box[0] <= (ch["x0"] + ch["x1"]) / 2 <= box[2]
            and box[1] <= (ch["top"] + ch["bottom"]) / 2 <= box[3]
            for ch in page.chars
        ):
            continue
        cells.append(Cell(text, tuple(round(v, 2) for v in box)))
    return cells


# A justified amount field can put a word gap inside the figure it prints after the currency: "€ 1 5,00",
# "€ 30 ,00", "€ 12,5 0", "€ 10, 00". The piece before the gap, right after the currency ...
_AMOUNT_HEAD = re.compile(r"(?:€|\b(?:EUR|CHF|USD|GBP|Euro))\s*(\d{1,3}(?:[.,]\d?)?)$", re.I)
# ... and how each kind of piece goes on. "1" + "500,00" is a thousands group and stays as printed.
_AMOUNT_TAILS = (
    (re.compile(r"\d{1,2}"), re.compile(r"\d{1,2},\d{2}")),  # "1" + "5,00"
    (re.compile(r"\d{1,3}"), re.compile(r"[.,]\d{2}")),  # "30" + ",00"
    (re.compile(r"\d{1,3}[.,]\d"), re.compile(r"\d")),  # "12,5" + "0"
    (re.compile(r"\d{1,3}[.,]"), re.compile(r"\d{2}")),  # "10," + "00"
)


# a figure or date printed with a space around each mark: "1 , 205 , 092 . 734", "05 / 31 / 2021" (SC-5.104)
_SPACED = re.compile(
    r"(?<![.,/] )\b(?:\d{1,3}(?: , \d{3})+(?: \. \d+)?|\d{1,3} \. \d+|\d\d / \d\d / \d{4})\b(?! [.,/] \d)"
)


def _closed_up(cell: Cell) -> Cell:
    """``cell`` without the spaces inside its figures and dates, each of them one word."""
    spans = [m.span() for m in _SPACED.finditer(cell.text)]
    if not spans:
        return cell
    texts: list[tuple[str, tuple]] = []
    ends = [at for at, _ in cell.words[1:]] + [len(cell.text) + 1]
    for (at, box), end in zip(cell.words, ends, strict=True):
        text = cell.text[at : end - 1]
        if texts and any(a < at < b for a, b in spans):
            before, old = texts[-1]
            box = (old[0], min(old[1], box[1]), box[2], max(old[3], box[3]))
            texts[-1] = (before + text, box)
        else:
            texts.append((text, box))
    words, at = [], 0
    for text, box in texts:
        words.append((at, box))
        at += len(text) + 1
    return replace(cell, text=" ".join(t for t, _ in texts), words=words)


def _split_amount(before: str, word: str) -> bool:
    """``word`` is the rest of the amount that ``before`` ends with, printed after its currency."""
    m = _AMOUNT_HEAD.search(before)
    return bool(m) and any(h.fullmatch(m.group(1)) and t.fullmatch(word) for h, t in _AMOUNT_TAILS)


def _beside(a: Cell, b: Cell) -> bool:
    return abs((a.bbox[1] + a.bbox[3]) / 2 - (b.bbox[1] + b.bbox[3]) / 2) <= 2


class _CharOrder(list):
    """Page characters whose ``index`` is a lookup. pdfplumber's ``dedupe_chars`` sorts by ``chars.index``,
    a scan per character: 7 of the 9 s spent reading a three-page KID. It returns members of this list, the
    first of any equal ones, so position by identity gives the same order."""

    def __init__(self, chars: list[dict]) -> None:
        super().__init__(chars)
        self._at = {id(c): i for i, c in enumerate(self)}

    def index(self, char: dict, *_: object) -> int:  # type: ignore[override]
        return self._at[id(char)]


def _digital_lines(page: pdfplumber.page.Page, number: int, ocr_lang: str = "eng+ita+deu+fra") -> list[Line]:
    def horizontal(o: dict) -> bool:
        if o.get("object_type") != "char":
            return True
        a, b, c, _d, *_ = o.get("matrix", (1, 0, 0, 1, 0, 0))
        # Drop rotated text such as watermarks. A page placed half a degree off still reads as rows, and
        # the matrix carries the font size, so the tilt is measured against it (SC-5.59).
        return a > 0 and abs(b) < 0.01 * a and abs(c) < 0.01 * a

    # Some PDFs draw each glyph twice, a fraction of a point apart, to fake bold (SC-5.38).
    marks = {id(page.chars[i]) for i in _footnote_chars(page.chars)} | _overlaid_blanks(page.chars)
    kept = page.filter(lambda o: horizontal(o) and id(o) not in marks)
    for ch in kept.chars:  # a skew of 0.0000001 makes pdfplumber read every letter as a word (SC-5.77)
        ch["upright"] = True
    kept.objects["char"] = _CharOrder(kept.chars)
    upright = kept.dedupe_chars()
    words = upright.extract_words(
        x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False, use_text_flow=False, return_chars=True
    )
    # merge words into cells: a horizontal gap wider than ~1.5 spaces starts a new column cell
    # text outside the shown page (printer's marks, hidden notes) is nothing a reader can check
    words = [
        w
        for w in words
        if 0 <= (w["x0"] + w["x1"]) / 2 <= page.width and 0 <= (w["top"] + w["bottom"]) / 2 <= page.height
    ]
    words.sort(key=lambda w: (round((w["top"] + w["bottom"]) / 2), w["x0"]))
    cells: list[Cell] = []
    chars: list[list[dict]] = []
    for w in words:
        bb = (w["x0"], w["top"], w["x1"], w["bottom"])
        if cells:
            prev = cells[-1]
            same_row = abs((prev.bbox[1] + prev.bbox[3]) / 2 - (bb[1] + bb[3]) / 2) <= 2
            # a word space grows with the font: a 25 pt page title is one cell, not one per word
            if same_row and 0 <= bb[0] - prev.bbox[2] < max(6, 0.4 * (bb[3] - bb[1])):
                before = cells[-2].text if len(cells) > 1 and _beside(cells[-2], prev) else ""
                if _split_amount(f"{before} {prev.text}", w["text"]):
                    # the rest of the figure: one word with the piece before it, no space between them
                    at, box = prev.words[-1]
                    words_ = [*prev.words[:-1], (at, (box[0], min(box[1], bb[1]), bb[2], max(box[3], bb[3])))]
                    text = prev.text + w["text"]
                else:
                    words_, text = [*prev.words, (len(prev.text) + 1, bb)], prev.text + " " + w["text"]
                cells[-1] = Cell(
                    text, (prev.bbox[0], min(prev.bbox[1], bb[1]), bb[2], max(prev.bbox[3], bb[3])), words_
                )
                chars[-1].extend(w["chars"])
                continue
        cells.append(Cell(w["text"], bb, [(0, bb)]))
        chars.append(list(w["chars"]))
    cells = [_closed_up(c) for c in cells]
    cells = [
        Cell(
            c.text,
            tuple(round(v, 2) for v in c.bbox),
            [(o, tuple(round(v, 2) for v in b)) for o, b in c.words],
            *_font(cs),
        )
        for c, cs in zip(cells, chars, strict=True)
    ]
    lines = _group(cells + _form_cells(page), number, "pdfplumber-text", 1.0)
    scanned = _embedded_lines(page, number, ocr_lang)
    if not scanned:
        return lines
    out = sorted(lines + scanned, key=lambda ln: ln.bbox[1])
    rejoin_split_words(out)
    return out


_BARE_AMOUNT = re.compile(r"[-+(]?\s*(?:CHF|EUR|USD|GBP)?\s*[\d'’., ]*\d[\d'’., ]*\)?\s*%?")


def _figure(text: str) -> bool:
    """An amount, a rate, an ISIN or an OCR-garbled number: the kind of run that skew pushes off its row."""
    return bool(_BARE_AMOUNT.fullmatch(text)) or (
        " " not in text.strip() and any(ch.isdigit() for ch in text)
    )


def _same_row(c: Cell, row: list[Cell]) -> bool:
    """A slightly skewed scan or photo drops the right-hand amount a few points below its label, past the
    centre tolerance. Join a figure (amount, rate, ISIN) to the row, or a label to a row holding only a
    figure, when it overlaps the row by most of its height and sits beside, not under, its cells
    (SC-5.23). Text next to text is left alone: two-column prose must not be glued into one row."""
    amount_joins = _figure(c.text) or (len(row) == 1 and _figure(row[0].text))
    if not amount_joins:
        return False
    top, bottom = min(x.bbox[1] for x in row), max(x.bbox[3] for x in row)
    overlap = min(bottom, c.bbox[3]) - max(top, c.bbox[1])
    height = min(c.bbox[3] - c.bbox[1], bottom - top)
    beside = all(c.bbox[0] >= x.bbox[2] or c.bbox[2] <= x.bbox[0] for x in row)
    return height > 0 and overlap >= 0.6 * height and beside


# U+2018, U+02BC, U+2032 and U+00B4 also print as a thousands mark ("CHF 2‘500"); every amount pattern
# downstream knows ' and ’ only. One character for one, so word offsets stay valid.
_GROUP_MARK = re.compile(r"(?<=\d)[‘ʼ′´](?=\d{3}(?!\d))")


def _group(
    cells: list[Cell], number: int, engine: str, conf: float, tol: float = 3.0, skew: bool = False
) -> list[Line]:
    cells.sort(key=lambda c: ((c.bbox[1] + c.bbox[3]) / 2, c.bbox[0]))
    lines: list[list[Cell]] = []
    for c in cells:
        yc = (c.bbox[1] + c.bbox[3]) / 2
        if lines:
            last = lines[-1]
            lyc = sum((x.bbox[1] + x.bbox[3]) / 2 for x in last) / len(last)
            if abs(yc - lyc) <= tol or (skew and _same_row(c, last)):
                last.append(c)
                continue
        lines.append([c])
    return [
        Line(
            number,
            [replace(c, text=_GROUP_MARK.sub("’", c.text)) for c in sorted(ln, key=lambda c: c.bbox[0])],
            engine,
            conf,
        )
        for ln in lines
    ]


def ocr_engine() -> str:
    """The reader used for scanned pages on this machine: ``PCE_OCR_ENGINE`` if set, else RapidOCR when
    it is installed and the memory limit leaves room for it, else Tesseract."""
    env = os.environ.get("PCE_OCR_ENGINE")
    if env in OCR_ENGINES:
        return env
    if not importlib.util.find_spec("rapidocr"):
        return "tesseract-ocr"
    mem = _memory_limit_mb()
    return "rapidocr" if mem is None or mem >= BASE_MB + PER_WORKER_MB + RAPID_EXTRA_MB else "tesseract-ocr"


def rapid(img, **kw):
    """Run the process's one RapidOCR engine (models load once, about a second; calls are serialised).

    RapidOCR keeps a call's ``use_*`` switches for the next calls, so every call states all three.
    The line classifier is off by default: on dark or noisy photos it turned upright lines upside down
    (hard photos: holdings 78 vs 64%, fees 88 vs 51%); pages are turned upright before OCR instead.
    """
    kw = {"use_det": True, "use_cls": False, "use_rec": True, **kw}
    from rapidocr import RapidOCR

    global _RAPID
    with _RAPID_LOCK:
        if _RAPID is None:
            _RAPID = RapidOCR(params={"Global.log_level": "critical"})
        return _RAPID(img, **kw)


# OCR on a poor copy splits a rate from its sign with a stray mark: "0.45.%", "0,30 ,%" (SC-5.30).
_SPLIT_PERCENT = re.compile(r"(\d)\s?[.,:;]\s?%")


def ocr_text(text: str) -> str:
    """OCR text with known misreads of a printed rate undone; digital text never passes through here."""
    return _SPLIT_PERCENT.sub(r"\1%", text.strip())


_LETTERS = re.compile(r"[^\W\d_]+")
_WORD = re.compile(r"[^\W\d_]{2,}")
# Core cost-report words the fee taxonomy does not spell out (EN, IT, DE, FR); a split word is joined
# only into a word known from here, the taxonomy or the page itself.
_COST_WORDS = frozenset(
    "investment investments amount service services product products charges ongoing incidental ancillary "
    "transaction transactions management custody commission commissions instrument instruments financial "
    "investimento importo servizio servizi prodotto prodotti commissione commissioni spese strumenti "
    "kosten betrag dienstleistung dienstleistungen produkt produkte gebühr gebühren transaktion "
    "montant frais produit produits".split()
)
_VOCAB: frozenset[str] | None = None


def _vocab() -> frozenset[str]:
    global _VOCAB
    if _VOCAB is None:
        from pce.extraction.vocab import load_taxonomy

        words = {
            w.lower()
            for r in load_taxonomy("fee_taxonomy")
            for k in ("label_en", "label_it")
            for w in _LETTERS.findall(r.get(k, ""))
        }
        _VOCAB = frozenset(words | _COST_WORDS)
    return _VOCAB


def rejoin_split_words(lines: list[Line]) -> None:
    """Join a word that OCR split in two ("Invest ment", "Amo unt", "Cos ts") on the page's OCR lines.

    A pair is joined when the joined word is known (fee taxonomy, core cost words, or printed whole on the
    same page), the second half is lowercase and not both halves are dictionary words: "per son" and
    "Mandatory Costs" stay. The page's own words do not count as halves: the split pieces are on it too.
    OCR cells carry no word boxes, so offsets cannot go stale. Digital text is left alone.
    """
    ocr = [ln for ln in lines if ln.engine in OCR_ENGINES]
    if not ocr:
        return
    words = _vocab()
    known = words | {w.lower() for ln in lines for w in _LETTERS.findall(ln.text) if len(w) >= 5}

    def join(text: str) -> str:
        tokens = text.split(" ")
        out: list[str] = []
        for tok in tokens:
            prev = out[-1] if out else ""
            if (
                _WORD.fullmatch(prev)
                and _WORD.fullmatch(tok)
                and tok.islower()
                and (prev + tok).lower() in known
                and not (prev.lower() in words and tok in words)
            ):
                out[-1] = prev + tok
            else:
                out.append(tok)
        return " ".join(out)

    for ln in ocr:
        ln.cells = [replace(c, text=join(c.text)) if " " in c.text else c for c in ln.cells]


Origin = tuple[float, float]


def _rapid_read(img, number: int, origin: Origin = (0.0, 0.0)) -> list[Line]:
    """RapidOCR lines of a picture rendered at ``OCR_DPI``, its top-left corner at ``origin`` (points)."""
    import numpy as np

    # onnxruntime already uses every core per call, so calls are serialised rather than run side by side
    res = rapid(np.array(img.convert("RGB")))
    scale = 72.0 / OCR_DPI
    cells, confs = [], []
    boxes = [] if res.boxes is None else res.boxes  # None on a blank page
    for box, text, score in zip(boxes, res.txts or (), res.scores or (), strict=True):
        if text.strip():
            xs, ys = [p[0] * scale + origin[0] for p in box], [p[1] * scale + origin[1] for p in box]
            bbox = tuple(round(float(v), 2) for v in (min(xs), min(ys), max(xs), max(ys)))
            cells.append(Cell(ocr_text(text), bbox))
            confs.append(float(score))
    # RapidOCR boxes one text run each and does not group them into lines; group by vertical centre.
    return _group(
        cells, number, "rapidocr", round(sum(confs) / len(confs), 3) if confs else 0.0, tol=4.0, skew=True
    )


def _tesseract_read(img, number: int, lang: str, origin: Origin = (0.0, 0.0)) -> list[Line]:
    """Tesseract lines of a picture rendered at ``OCR_DPI``, its top-left corner at ``origin`` (points)."""
    import pytesseract

    try:  # SC-11.21: one pathological page must not hold the worker; it stays without OCR lines
        data = pytesseract.image_to_data(
            img, lang=lang, output_type=pytesseract.Output.DICT, config="--psm 6", timeout=OCR_PAGE_TIMEOUT_S
        )
    except RuntimeError as exc:  # pytesseract's timeout error
        if "timeout" not in str(exc).lower():
            raise
        log.error("OCR page timeout")
        return []
    scale = 72.0 / OCR_DPI
    ox, oy = origin
    groups: dict[tuple[int, int, int], list[tuple[str, tuple[float, float, float, float], float]]] = {}
    for i, word in enumerate(data["text"]):
        w = (word or "").strip()
        conf = float(data["conf"][i])
        if not w or conf < 0:
            continue
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        x, y, wd, ht = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
        groups.setdefault(key, []).append(
            (w, (x * scale + ox, y * scale + oy, (x + wd) * scale + ox, (y + ht) * scale + oy), conf)
        )
    lines = []
    for words in groups.values():
        words.sort(key=lambda t: t[1][0])
        # merge words into cells; a gap wider than ~2 spaces starts a new cell (column)
        cells: list[Cell] = []
        confs = []
        for w, bb, cf in words:
            confs.append(cf)
            if cells and bb[0] - cells[-1].bbox[2] < 9:
                prev = cells[-1]
                cells[-1] = Cell(
                    prev.text + " " + w,
                    (prev.bbox[0], min(prev.bbox[1], bb[1]), bb[2], max(prev.bbox[3], bb[3])),
                )
            else:
                cells.append(Cell(w, bb))
        cells = [Cell(ocr_text(c.text), tuple(round(v, 2) for v in c.bbox)) for c in cells]
        lines.append(Line(number, cells, "tesseract-ocr", round(sum(confs) / len(confs) / 100, 3)))
    lines.sort(key=lambda ln: (ln.bbox[1], ln.bbox[0]))
    return lines


def _read_image(img, number: int, lang: str, origin: Origin = (0.0, 0.0)) -> list[Line]:
    """Lines of a rendered picture, read by the OCR engine of this machine."""
    if ocr_engine() == "rapidocr":
        return _rapid_read(img, number, origin)
    return _tesseract_read(img, number, lang, origin)


def _rapid_lines(pdf: pypdfium2.PdfDocument, index: int, number: int) -> list[Line]:
    with ocr_slot():
        with _PDFIUM_LOCK:
            img = pdf[index].render(scale=OCR_DPI / 72).to_pil()
        return _rapid_read(img, number)


def _ocr_lines(pdf: pypdfium2.PdfDocument, index: int, number: int, lang: str) -> list[Line]:
    with ocr_slot():
        with _PDFIUM_LOCK:
            img = pdf[index].render(scale=OCR_DPI / 72).to_pil()
        return _read_image(img, number, lang)


# A picture at least this wide and high (points) can hold a table; logos, icons and rules are smaller.
EMBEDDED_MIN_WIDTH, EMBEDDED_MIN_HEIGHT = 100.0, 40.0
CALLOUT_MAX = 20.0  # a marker (letter in a box, arrow) drawn over a picture is at most this big


def _embedded_scans(page: pdfplumber.page.Page) -> list[tuple[tuple[float, float, float, float], list]]:
    """Boxes of pictures on a born-digital page that may hold printed text the text layer lacks, each with
    the boxes of small markers drawn over it (SC-5.12).

    A fee table pasted into a report as a picture has no characters in the text layer. A picture with
    text printed over it is a background or already transcribed, so it is left alone.
    """
    boxes = [
        (
            max(0.0, im["x0"]),
            max(0.0, im["top"]),
            min(float(page.width), im["x1"]),
            min(float(page.height), im["bottom"]),
        )
        for im in page.images
    ]
    centres = [((ch["x0"] + ch["x1"]) / 2, (ch["top"] + ch["bottom"]) / 2) for ch in page.chars]
    out = []
    for i, (x0, y0, x1, y1) in enumerate(boxes):
        if x1 - x0 < EMBEDDED_MIN_WIDTH or y1 - y0 < EMBEDDED_MIN_HEIGHT:
            continue
        if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in centres):
            continue
        callouts = [
            b
            for b in boxes[i + 1 :]  # painted after the picture, so on top of it
            if b[0] >= x0
            and b[1] >= y0
            and b[2] <= x1
            and b[3] <= y1
            and max(b[2] - b[0], b[3] - b[1]) <= CALLOUT_MAX
        ]
        out.append(((x0, y0, x1, y1), callouts))
    return out


# Text converted to outlines: each glyph is a small filled path. A block of at least this many such paths,
# with no characters on it, is printed text the text layer lacks (a designer's table exported as vectors).
GLYPH_MAX = 25.0  # a glyph outline is at most this wide and high (points)
OUTLINE_MIN_GLYPHS = 40
OUTLINE_GAP = 24.0  # glyphs closer than this belong to the same block
LETTERHEAD = 0.15  # top share of the page where banks print their logo
OUTLINE_MAX_MEDIAN = 12.0  # median glyph height of body text; logos are drawn bigger


def _outlined_text(page: pdfplumber.page.Page) -> list[tuple[float, float, float, float]]:
    """Boxes of blocks of glyph outlines on a born-digital page that hold no characters.

    Glyph outlines drawn on top of characters (fake bold, shadows) are skipped, so only text that exists
    solely as vector paths is returned. Pages without many small filled paths cost one pass over them.
    """
    curves = [
        c
        for c in page.curves
        if c.get("fill") and 1.0 <= c["bottom"] - c["top"] <= GLYPH_MAX and c["x1"] - c["x0"] <= GLYPH_MAX
    ]
    if len(curves) < OUTLINE_MIN_GLYPHS:
        return []
    text_rows: dict[int, list[tuple[float, float]]] = {}
    for ch in page.chars:
        for r in range(int(ch["top"]) // 10, int(ch["bottom"]) // 10 + 1):
            text_rows.setdefault(r, []).append((ch["x0"], ch["x1"]))

    def on_text(c: dict) -> bool:
        return any(
            x0 - 1 <= c["x1"] and c["x0"] <= x1 + 1
            for r in range(int(c["top"]) // 10, int(c["bottom"]) // 10 + 1)
            for x0, x1 in text_rows.get(r, ())
        )

    glyphs = [c for c in curves if not on_text(c)]
    heights = sorted(c["bottom"] - c["top"] for c in glyphs)
    # logos and display type are drawn as outlines too; body text is small
    median = heights[len(heights) // 2] if heights else 0.0
    if len(glyphs) < OUTLINE_MIN_GLYPHS or median > OUTLINE_MAX_MEDIAN:
        return []
    blocks = [[c["x0"], c["top"], c["x1"], c["bottom"], 1.0] for c in glyphs]  # box and glyph count
    merged = True
    while merged:
        merged, out_blocks = False, []
        for box in blocks:
            for b in out_blocks:
                if _near(b, box):
                    b[:] = [
                        min(b[0], box[0]),
                        min(b[1], box[1]),
                        max(b[2], box[2]),
                        max(b[3], box[3]),
                        b[4] + box[4],
                    ]
                    merged = True
                    break
            else:
                out_blocks.append(box)
        blocks = out_blocks
        if not merged:  # a table row runs across columns: blocks side by side make one band
            for i, a in enumerate(blocks):
                b = next((b for b in blocks[i + 1 :] if a[1] < b[3] and b[1] < a[3]), None)
                if b is not None:
                    a[:] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]), a[4] + b[4]]
                    blocks.remove(b)
                    merged = True
                    break
    centres = [((ch["x0"] + ch["x1"]) / 2, (ch["top"] + ch["bottom"]) / 2) for ch in page.chars]
    out = []
    for x0, y0, x1, y1, n in blocks:
        if n < OUTLINE_MIN_GLYPHS or x1 - x0 < EMBEDDED_MIN_WIDTH or y1 - y0 < EMBEDDED_MIN_HEIGHT:
            continue
        if any(x0 <= x <= x1 and y0 <= y <= y1 for x, y in centres):
            continue
        if y1 < LETTERHEAD * float(page.height):  # a logo in the letterhead, drawn as outlines
            continue
        pad = 4.0
        out.append(
            (
                max(0.0, x0 - pad),
                max(0.0, y0 - pad),
                min(float(page.width), x1 + pad),
                min(float(page.height), y1 + pad),
            )
        )
    return out


def _near(a: list[float], b: list[float]) -> bool:
    return (
        a[0] - OUTLINE_GAP <= b[2]
        and b[0] <= a[2] + OUTLINE_GAP
        and a[1] - OUTLINE_GAP <= b[3]
        and b[1] <= a[3] + OUTLINE_GAP
    )


def _embedded_lines(page: pdfplumber.page.Page, number: int, lang: str) -> list[Line]:
    """OCR lines of the pictures on a born-digital page, in page coordinates (SC-5.12).

    The page is rendered rather than the image stream decoded, so masks, rotation and scaling are applied
    as printed. Markers drawn over a picture ("A", "B" in a box next to a figure) are blanked first: OCR
    glues them to the number beside them.
    """
    scans = _embedded_scans(page) + [(box, []) for box in _outlined_text(page)]
    if not scans:
        return []
    from PIL import ImageDraw

    scale = OCR_DPI / 72
    lines: list[Line] = []
    with ocr_slot():
        with _PDFIUM_LOCK:
            img = page.to_image(resolution=OCR_DPI).original.convert("RGB")
        draw = ImageDraw.Draw(img)
        for _box, callouts in scans:
            for b in callouts:
                draw.rectangle([v * scale for v in b], fill="white")
        for box, _callouts in scans:
            crop = img.crop(tuple(round(v * scale) for v in box))
            lines += _read_image(crop, number, lang, (box[0], box[1]))
    return lines


def _drawn_tables(page: pdfplumber.page.Page, number: int) -> list[tuple[Box, list[Box]]]:
    """The ruled tables of a page. Read while the page is open: opening it again doubles the reading time."""
    try:
        return [(t.bbox, t.cells) for t in page.find_tables() if len(t.cells) >= 4]
    except Exception:  # pdfminer raises several types on odd drawings: read the page without tables
        log.warning("ruled tables not read on page %d", number, exc_info=True)
        return []


_UNREADABLE = re.compile(r"[\ue000-\uf8ff]|\(cid:\d+\)")


def _has_text(text: str) -> bool:
    """Whether a page's text layer can be read. Some PDFs draw real letters whose codes name none (private
    characters, "(cid:12)"): such a page is read as an image (SC-5.99)."""
    readable = _UNREADABLE.sub("", text).strip()
    letters = sum(not ch.isspace() for ch in readable)
    return len(readable) >= MIN_TEXT_CHARS and letters >= len(_UNREADABLE.findall(text))


def read_pdf(
    path_or_bytes, ocr_lang: str = "eng+ita+deu+fra", max_pages: int = 200, only: int | None = None
) -> list[PageInfo]:
    """The pages of a PDF, or page ``only`` (from 1) alone."""
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else open(path_or_bytes, "rb").read()
    try:
        plumber = open_plumber(data, raise_unicode_errors=False)
    except Exception as exc:  # pdfminer raises several types for encrypted/corrupt files
        raise ValueError(f"unreadable or encrypted PDF: {type(exc).__name__}") from exc
    with plumber:
        if len(plumber.pages) > max_pages:
            raise ValueError(f"PDF has {len(plumber.pages)} pages; limit is {max_pages}")
        wanted = [i for i in range(len(plumber.pages)) if only in (None, i + 1)]
        routes = {i: _has_text(plumber.pages[i].extract_text() or "") for i in wanted}
        pdfium = None if all(routes.values()) else open_pdfium(data)
        workers = min(ocr_workers(), list(routes.values()).count(False)) or 1
        with ThreadPoolExecutor(workers) as pool:
            ocr = {
                i: pool.submit(_ocr_lines, pdfium, i, i + 1, ocr_lang)
                for i, digital in routes.items()
                if not digital
            }
            pages = []
            for i in wanted:
                page = plumber.pages[i]
                drawn = _drawn_tables(page, i + 1) if routes[i] else []
                if routes[i]:
                    lines, engine = _digital_lines(page, i + 1, ocr_lang), "pdfplumber-text"
                else:
                    lines = ocr[i].result()
                    engine = lines[0].engine if lines else ocr_engine()
                    rejoin_split_words(lines)
                pages.append(
                    PageInfo(
                        i + 1, round(float(page.width), 2), round(float(page.height), 2), engine, lines, drawn
                    )
                )
        if pdfium is not None:
            pdfium.close()
    return pages
