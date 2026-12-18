"""Optional context reader: a local vision-language model names the headings of a fee table.

The rules read almost every number but lose its context on layouts they were not written for (two-level
column headers, a product named once above a block of rows, a table title far above its rows). A small
local model (Qwen3-VL, Apache-2.0, llama.cpp ``llama-server`` on a loopback address) sees a picture of
the page region that holds the numbers and lists the texts that give them context, one per line:

    T | section title > table title        a heading above a table or block of rows
    G | row-group label                    names several rows (sub-heading row, or a cell spanning rows)
    C | top header > sub header            a column header, every level

The model only says WHICH printed texts are headings. Each one is then found in the page's own text
(no match on the page, no use), and geometry decides which numbers it covers: a column header covers the
numbers below it in its x-band, a title the numbers below it until the next title, a row-group label its
rows. Asking for one line per number instead was measured at 12 s per number on a 4-core CPU (hours for a
price list); headings take about a minute a page.

What this step may do, and nothing else:

- add heading words to a fact's label when they are missing from it (always words printed on the page);
- give a bare amount the unit its column header prints (a currency code, or "%" which makes it a rate).

It never changes a value and never adds a fact. It is OFF unless ``PCE_VLM_CONTEXT`` is set:

    PCE_VLM_CONTEXT=cache   use stored answers only (no model needed at run time)
    PCE_VLM_CONTEXT=on      ask the server at PCE_VLM_CONTEXT_URL (default http://127.0.0.1:8092) for
                            pages without a stored answer; a server that is down changes nothing

Answers are stored under ``PCE_VLM_CONTEXT_DIR`` (default var/factory/stored/vlm-context) as
``<document sha256, 16 hex>-p<page>.txt``, the model's lines as it wrote them.
"""

from __future__ import annotations

import base64
import difflib
import hashlib
import io
import json
import os
import re
import unicodedata
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from . import layout
from .layout import PageInfo
from .models import Fact

DEFAULT_URL = "http://127.0.0.1:8092"
DEFAULT_DIR = Path(__file__).resolve().parents[4] / "var" / "factory" / "stored" / "vlm-context"
FEE_KINDS = {"fee_observed", "fee_rule", "product_cost", "cash_debit", "reported", "fee_mention"}
HEAD_ROOM = 150.0  # points above the first number: where a table prints its title and column headers
MAX_SIDE = 1280  # pixels: Qwen3-VL reads 8-9 pt table text at this size; larger only costs CPU time
HEADER_STACK_GAP = 30.0  # points between two levels of one column header block
TITLE_OUTDENT = 60.0  # points a block title may start left of its rows
MAX_TOKENS = 700  # headings of a dense page; a longer answer is a model that started to loop
_WORD = re.compile(r"[a-z]{3,}")
_ISO = re.compile(r"\b(CHF|EUR|USD|GBP|JPY|CAD|AUD|SEK|NOK|DKK|ZAR|HKD|SGD|NZD|PLN|CZK|HUF)\b")
_LINE = re.compile(r"^\W*([TGC])\s*\|\s*(.+)$")
Box = tuple[float, float, float, float]

PROMPT = """The picture shows part of a bank fee or cost document with one or more tables of numbers.
List the printed texts that give the numbers their context. Copy each text exactly as printed, one per line:
T | heading or title printed above a table or above a block of rows. If a block title stands under a \
section title, write: section title > block title
G | label that names a group of several rows: a sub-heading row inside a table, or a cell at the left \
that spans several rows
C | column header above numbers. If headers have two or three levels, write: top header > sub header
List them top to bottom, left to right, each once. Do not list ordinary row labels, numbers, notes or \
running text. Every line starts with T |, G | or C |. Write END when done.
Example of the answer format (the words are from another document):
T | Custody account fees > Standard custody
C | Fee per year > in %
C | Minimum
G | Swiss equities
END"""


def _norm(text: str | None) -> str:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _words(text: str | None) -> set[str]:
    return set(_WORD.findall(_norm(text)))


@dataclass
class Placed:
    """A heading found in the page's text."""

    box: Box
    text: str
    size: float = 0.0
    bold: bool = False
    after: Box | None = None  # the next text cell on the heading's own line
    unit: str = ""  # "%" or a currency the heading prints


def mode() -> str:
    """off | cache | on."""
    m = os.environ.get("PCE_VLM_CONTEXT", "").lower()
    return m if m in ("cache", "on") else "off"


def store_dir() -> Path:
    return Path(os.environ.get("PCE_VLM_CONTEXT_DIR") or DEFAULT_DIR)


def page_key(data: bytes, page: int) -> str:
    return f"{hashlib.sha256(data).hexdigest()[:16]}-p{page}"


# ---------- the picture and the question ----------


def candidates(facts: list[Fact], page: int) -> list[Fact]:
    """Fee figures of one page that have a box."""
    return [
        f
        for f in facts
        if f.kind in FEE_KINDS and f.value is not None and f.evidence.bbox and (f.evidence.page or 1) == page
    ]


def crop_box(facts: list[Fact], page: PageInfo) -> Box:
    """The rows that hold the numbers at full page width, with room above for titles and column headers."""
    top = min(f.evidence.bbox[1] for f in facts)
    bottom = max(f.evidence.bbox[3] for f in facts)
    return (0.0, max(0.0, top - HEAD_ROOM), page.width, min(page.height, bottom + 20.0))


def render(data: bytes, page: int, box: Box) -> bytes:
    doc = layout.open_pdfium(data)
    try:
        pg = doc[page - 1]
        w, h = pg.get_size()
        scale = min(MAX_SIDE / max(box[2] - box[0], box[3] - box[1]), 150 / 72)
        crop = (max(box[0], 0), max(h - box[3], 0), max(w - box[2], 0), max(box[1], 0))
        img = pg.render(scale=scale, crop=crop).to_pil()
    finally:
        doc.close()
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


def ask(url: str, png: bytes) -> str:
    """One question to the loopback llama-server."""
    from ..evaluation.factory.local_vlm import check_url  # one loopback rule for every local model call

    body = {
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {"url": "data:image/png;base64," + base64.b64encode(png).decode()},
                    },
                    {"type": "text", "text": PROMPT},
                ],
            }
        ],
        "temperature": 0,
        "max_tokens": MAX_TOKENS,
        "repeat_penalty": 1.1,
        "stop": ["END"],
    }
    req = urllib.request.Request(  # noqa: S310 - http to a loopback host, checked by check_url
        f"{check_url(url)}/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    with opener.open(req, timeout=3600) as r:
        return json.load(r)["choices"][0]["message"]["content"]


def parse(text: str) -> list[str]:
    """'T | a > b' lines -> heading texts, every level its own heading. The model's kind letter and nesting
    are not trusted (a small model mixes them up): where a heading applies is decided on the page."""
    out: list[str] = []
    for ln in text.splitlines():
        m = _LINE.match(ln.strip())
        if not m:
            continue
        for level in m.group(2).split(">"):
            level = level.strip(" *`")
            sentence = level.endswith(".") and len(level.split()) > 8  # running text, not a heading
            if level and level != "-" and level not in out and not sentence:
                out.append(level)
    return out


def read_page(data: bytes, page: PageInfo, facts: list[Fact], url: str | None) -> list[str]:
    """Stored headings for the page; with a server ``url``, a page never asked before is asked and stored."""
    path = store_dir() / f"{page_key(data, page.number)}.txt"
    if path.exists():
        return parse(path.read_text(encoding="utf-8"))
    cands = candidates(facts, page.number)
    if not url or not cands:
        return []
    try:
        text = ask(url, render(data, page.number, crop_box(cands, page)))
    except OSError:  # no server: the rules' labels stand, nothing is stored
        return []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.strip() + "\n", encoding="utf-8")
    return parse(text)


# ---------- find each heading in the page's own text ----------


def _styles(page: PageInfo) -> list[tuple[Box, float, bool]]:
    return [(tuple(c.bbox), c.size, c.bold) for ln in page.lines for c in ln.cells]


def _row_starts(page: PageInfo) -> list[tuple[float, float, float]]:
    """(top, bottom, left edge) of every text line."""
    return [(ln.bbox[1], ln.bbox[3], ln.bbox[0]) for ln in page.lines if ln.cells]


def _page_words(page: PageInfo, numbers: bool = False) -> list[tuple[str, Box]]:
    """Every word of the page, normalised, with its box; ``numbers`` adds tokens starting with a digit."""
    out = []
    for ln in page.lines:
        for c in ln.cells:
            starts = [o for o, _ in c.words] + [len(c.text)]
            named = [(c.text[o : starts[i + 1]], b) for i, (o, b) in enumerate(c.words)]
            for w, b in named or [(c.text, c.bbox)]:
                for tok in _WORD.findall(_norm(w)):
                    out.append((tok, tuple(b)))
                if numbers and w.strip()[:1].isdigit():
                    out.append((w.strip(), tuple(b)))
    return out


def _holds(outer: Box, inner: Box) -> bool:
    return (
        outer[0] - 1 <= inner[0]
        and inner[2] <= outer[2] + 1
        and outer[1] - 1 <= inner[1]
        and inner[3] <= outer[3] + 1
    )


def _union(boxes: list[Box]) -> Box:
    return (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )


def _cells(page: PageInfo) -> list[tuple[Box, list[tuple[str, Box]]]]:
    """Every text cell of the page in reading order: its box and its words (normalised) with their boxes."""
    out = []
    for ln in page.lines:
        for c in ln.cells:
            starts = [o for o, _ in c.words] + [len(c.text)]
            named = [(c.text[o : starts[i + 1]], tuple(b)) for i, (o, b) in enumerate(c.words)]
            toks = [(t, b) for w, b in named or [(c.text, tuple(c.bbox))] for t in _WORD.findall(_norm(w))]
            if toks:
                out.append((tuple(c.bbox), toks))
    return out


def _same(a: str, b: str) -> bool:
    """Equal words, or one misread letter in a longer word (the model writes ANNI for ANNUI)."""
    return a == b or (min(len(a), len(b)) >= 4 and difflib.SequenceMatcher(None, a, b).ratio() >= 0.8)


def _next_line(cells: list[tuple[Box, list[tuple[str, Box]]]], i: int, first: Box) -> int | None:
    """The cell a wrapped heading continues in: right below cell ``i``, under the heading's first line."""
    box = cells[i][0]
    height = box[3] - box[1]
    below = [
        j
        for j in range(i + 1, len(cells))
        if 0 < cells[j][0][1] - box[1] <= 1.8 * height + 2
        and cells[j][0][0] < first[2]
        and first[0] < cells[j][0][2]
        and cells[j][0][1] >= box[3] - 2
    ]
    return min(below, key=lambda j: cells[j][0][1]) if below else None


def locate(text: str, cells: list[tuple[Box, list[tuple[str, Box]]]]) -> list[Box]:
    """Every place the page prints this text: its words in order inside one text cell, continued on the
    line below when the heading wraps. One word of three may differ (a misread or dropped word). A match
    in the middle of a cell is a phrase of running text, not a heading. Text the page does not print
    gives no box, so it can never reach a label."""
    want = _WORD.findall(_norm(text))
    if not want:
        return []
    need = len(want) if len(want) <= 2 else -(-2 * len(want) // 3)
    out: list[Box] = []
    for ci, (cbox, toks) in enumerate(cells):
        for start, (tok, _) in enumerate(toks):
            if not _same(tok, want[0]):
                continue
            got: list[Box] = []
            cur, idx, wi = ci, start, 0
            while wi < len(want):
                row = cells[cur][1]
                if idx >= len(row):
                    nxt = _next_line(cells, cur, cbox)
                    if nxt is None:
                        break
                    cur, idx = nxt, 0
                    continue
                if _same(row[idx][0], want[wi]):
                    got.append(row[idx][1])
                    idx += 1
                    wi += 1
                elif wi + 1 < len(want) and _same(row[idx][0], want[wi + 1]):
                    wi += 1  # the page lacks a word the model wrote
                elif idx + 1 < len(row) and _same(row[idx + 1][0], want[wi]):
                    idx += 1  # the model dropped a word the page prints
                else:
                    break
            # inside a longer text: it neither begins its cell nor ends one on the same line
            mid_cell = start > 0 and (cur != ci or idx < len(toks))
            if len(got) >= need and not mid_cell:
                box = _union(got)
                if not any(_overlap(box, o) for o in out):
                    out.append(box)
    return out


def _unit(text: str) -> str:
    iso = _ISO.search(text.upper())
    if "%" in text:
        return "%"
    if iso:
        return iso.group(1)
    return "EUR" if "€" in text else ""


def place(headings: list[str], page: PageInfo) -> list[Placed]:
    words = _cells(page)
    styles = _styles(page)
    raw = _raw_words(page)
    out: list[Placed] = []
    for h in headings:
        toks = _WORD.findall(_norm(h))
        if toks and all(_ISO.fullmatch(t.upper()) for t in toks):
            continue  # "CHF", "EUR": a unit note under a table, not a heading
        boxes = [
            b
            for b in locate(h, words)
            if not any(_overlap(b, p.box) and p.text for p in out if _holds(p.box, b))
        ]
        for box in boxes:
            size, bold = next(
                ((sz, bd) for b, sz, bd in styles if _holds(b, (box[0], box[1], box[0], box[1]))),
                (0.0, False),
            )
            # the label gets the page's own words inside the box, not the model's spelling of them
            printed = " ".join(w for w, b in raw if _holds(box, b))
            # a unit sign has no letters, so it is not among the matched words ("% of" above "Investment"):
            # the model's unit counts when a cell at the heading prints it together with words. A cell
            # that holds the sign alone is a column of its own ("amount | %"), not this heading's unit.
            near = (box[0] - 40, box[1] - 14, box[2] + 40, box[3] + 14)
            around = " ".join(
                c.text
                for ln in page.lines
                for c in ln.cells
                if _overlap(near, tuple(c.bbox))
                and any(ch.isalpha() for ch in c.text)
                and not _holds(tuple(c.bbox), box)
            )
            unit = _unit(printed) or (_unit(h) if _unit(h) == _unit(around) else "")
            out.append(Placed(box, printed or h, size, bold, _cell_after(box, page), unit))
    # "Income" also matches inside the heading "Fixed income": there the longer heading is what is printed
    return [p for p in out if not any(_inside(p, q) for q in out)]


def _cell_after(box: Box, page: PageInfo) -> Box | None:
    cy = (box[1] + box[3]) / 2
    ln = next((ln for ln in page.lines if ln.cells and ln.bbox[1] - 1 <= cy <= ln.bbox[3] + 1), None)
    nxt = next((c for c in ln.cells if c.bbox[0] >= box[2] - 1), None) if ln else None
    return tuple(nxt.bbox) if nxt else None


def _overlap(a: Box, b: Box) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def _raw_words(page: PageInfo) -> list[tuple[str, Box]]:
    """The page's words as printed, in reading order."""
    out = []
    for ln in page.lines:
        for c in ln.cells:
            starts = [o for o, _ in c.words] + [len(c.text)]
            named = [(c.text[o : starts[i + 1]].strip(), tuple(b)) for i, (o, b) in enumerate(c.words)]
            out += [(w, b) for w, b in named or [(c.text, tuple(c.bbox))] if w]
    return out


def _inside(p: Placed, q: Placed) -> bool:
    return (
        q is not p
        and len(_words(q.text)) > len(_words(p.text))
        and q.box[0] - 2 <= p.box[0]
        and p.box[2] <= q.box[2] + 2
        and q.box[1] - 2 <= p.box[1]
        and p.box[3] <= q.box[3] + 2
    )


# ---------- which numbers a heading covers ----------


def _columns(f: Fact, placed: list[Placed], rows: list[tuple[float, float, float]]) -> list[Placed]:
    """The column headers of a number, outermost first: the nearest heading above it whose x-band holds
    it, and the header levels stacked right above that one (a spanning header's band holds it too). A
    heading that starts at the left edge of the number's row is a title over the row labels, not a column."""
    x0, y0, x1, y1 = f.evidence.bbox
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    row_left = min((left for top, bottom, left in rows if top - 1 <= cy <= bottom + 1), default=0.0)
    fit = [
        p
        for p in placed
        if p.box[3] <= y0 + 2
        and p.box[0] > row_left + 8
        and (p.box[0] - 6 <= cx <= p.box[2] + 6 or x0 <= (p.box[0] + p.box[2]) / 2 <= x1)
    ]
    fit.sort(key=lambda p: -p.box[3])
    leaf = None
    for p in fit:
        # the innermost header is set over its column: centred on it, or flush with it left or right
        pc, pw = (p.box[0] + p.box[2]) / 2, p.box[2] - p.box[0]
        if abs(pc - cx) <= max(10.0, 0.35 * pw) or abs(p.box[2] - x1) <= 6 or abs(p.box[0] - x0) <= 4:
            leaf = p
            break
    if leaf is None:
        return []
    out = [leaf]
    for _ in range(2):
        # a header spanning several columns is centred over the span, so its own text need not stand
        # above this column: of the headers side by side on the next line up, the nearest sideways spans it
        cur = out[-1]
        ups = [
            p
            for p in placed
            if p.box[3] <= cur.box[1] + 2
            and cur.box[1] - p.box[3] <= HEADER_STACK_GAP
            and p.box[0] > row_left + 8
        ]
        if not ups:
            break
        line = max(p.box[3] for p in ups)
        band = [p for p in ups if line - p.box[3] <= 6]
        if len(band) < 2:  # one text alone above the header row is the table's title, not a header level
            break
        mid = (cur.box[0] + cur.box[2]) / 2
        out.append(min(band, key=lambda p: abs((p.box[0] + p.box[2]) / 2 - mid)))
    return out[::-1]


def _real_columns(cols: list[list[Placed]]) -> list[list[Placed]]:
    """A heading over a single number, with no other column header beside it, is a title that happens to
    stand above that number: a column has several rows, or neighbours."""
    leaves = [c[-1] for c in cols if c]
    uses: dict[int, int] = {}
    for p in leaves:
        uses[id(p)] = uses.get(id(p), 0) + 1

    def real(p: Placed) -> bool:
        return uses[id(p)] >= 2 or any(q is not p and abs(q.box[3] - p.box[3]) <= 3 for q in leaves)

    return [c if c and real(c[-1]) else [] for c in cols]


def _row_labels(placed: list[Placed], heads: list[Placed], facts: list[Fact], page: PageInfo) -> list[Placed]:
    """Headings that are really the label of one table row: the next cell on their line is not a heading
    and stands in a column that holds numbers on other lines ("Transfer out | free of charge")."""
    out = []
    for p in placed:
        if any(p is h for h in heads):
            continue
        cy = (p.box[1] + p.box[3]) / 2
        ln = next((ln for ln in page.lines if ln.cells and ln.bbox[1] - 1 <= cy <= ln.bbox[3] + 1), None)
        nxt = next((c for c in ln.cells if c.bbox[0] >= p.box[2] - 1), None) if ln else None
        if nxt is None or any(_holds(nxt.bbox, q.box) for q in placed):
            continue
        below = sum(
            1
            for f in facts
            if nxt.bbox[0] <= (f.evidence.bbox[0] + f.evidence.bbox[2]) / 2 <= nxt.bbox[2]
            and not (ln.bbox[1] - 1 <= (f.evidence.bbox[1] + f.evidence.bbox[3]) / 2 <= ln.bbox[3] + 1)
        )
        if below >= 2:
            out.append(p)
    return out


def _above(
    box: Box, placed: list[Placed], skip: list[Placed], left: float, same_line: bool = True
) -> Placed | None:
    """The nearest heading above ``box`` (or left of it on its own line) that starts at or left of
    ``left``; of two on one line (two tables side by side) the one nearest to the left."""
    fit = [
        p
        for p in placed
        if p.box[0] <= left
        and (
            p.box[3] <= box[1] + 2
            or (same_line and p.after is not None and p.box[1] <= box[1] + 2 and _holds(p.after, box))
        )
        and not any(p is q for q in skip)
    ]
    if not fit:
        return None
    last = max(p.box[3] for p in fit)
    return max((p for p in fit if last - p.box[3] <= 6), key=lambda p: p.box[0])


def _not_row_labels(placed: list[Placed], words: list[tuple[str, Box]]) -> list[Placed]:
    """A text directly followed by a number on its own line ("Over 1,000,000 0.95 %") is a row label the
    model listed by mistake, not a heading."""

    def labels_a_row(p: Placed) -> bool:
        cy = (p.box[1] + p.box[3]) / 2
        after = [
            (b[0], t)
            for t, b in words
            if b[1] - 1 <= cy <= b[3] + 1 and p.box[2] - 1 <= b[0] <= p.box[2] + 150
        ]
        return bool(after) and min(after)[1][:1].isdigit()

    return [p for p in placed if not labels_a_row(p)]


def _title(f: Fact, placed: list[Placed], heads: list[Placed], page: PageInfo) -> Placed | None:
    """The title of the block a number stands in. On a page with several text columns the nearest heading
    above may belong to the column beside it, so headings that start near the number's own row label come
    first; only when there is none does any heading above count."""
    x0, y0, x1, y1 = f.evidence.bbox
    cy = (y0 + y1) / 2
    ln = next((ln for ln in page.lines if ln.cells and ln.bbox[1] - 1 <= cy <= ln.bbox[3] + 1), None)
    labels = (
        [c.bbox[0] for c in ln.cells if c.bbox[0] <= x0 + 1 and c.text.lstrip()[:1].isalpha()] if ln else []
    )
    own = [p for p in placed if p.box[0] >= max(labels) - TITLE_OUTDENT] if labels else placed
    box = (x0, y0, x1, y1)
    return _above(box, own, heads, (x0 + x1) / 2) or _above(box, placed, heads, (x0 + x1) / 2)


def _alike(a: Placed, b: Placed) -> bool:
    return abs(a.box[0] - b.box[0]) <= 3 and abs(a.size - b.size) <= 0.3 and a.bold == b.bold


def _section(title: Placed, placed: list[Placed], owns: dict[int, int], skip: list[Placed]) -> Placed | None:
    """The section a block title stands under. The heading above it is its section when that heading has
    (almost) no rows of its own; when it is a look-alike block with rows, both share that block's section."""
    cur = title
    for _ in range(12):
        up = _above(cur.box, placed, skip, cur.box[0] + 5, same_line=False)
        if up is None:
            return None
        if not owns.get(id(up)):
            return up
        if not _alike(up, cur):
            return None
        cur = up
    return None


def merge(facts: list[Fact], headings: list[str], page: PageInfo) -> int:
    """Add the headings to the facts they cover. Returns how many facts changed."""
    cands = candidates(facts, page.number)
    placed = _not_row_labels(place(headings, page), _page_words(page, numbers=True))
    rows = _row_starts(page)
    cols = [_columns(f, placed, rows) for f in cands]
    cols = _real_columns(cols)
    heads = [p for c in cols for p in c]  # a column header of one number is no title for another
    heads += _row_labels(placed, heads, cands, page)
    # a footnote the model listed is set smaller than the rows of numbers; a title never is
    sizes = sorted(
        c.size
        for f in cands
        for ln in page.lines
        for c in ln.cells
        if c.size and _holds(c.bbox, tuple(f.evidence.bbox))
    )
    if sizes:
        heads += [p for p in placed if p.size and p.size < sizes[len(sizes) // 2] - 0.4]
    titles = [_title(f, placed, heads, page) for f in cands]
    owns: dict[int, int] = {}
    for t in titles:
        if t is not None:
            owns[id(t)] = owns.get(id(t), 0) + 1
    changed = 0
    for f, col, title in zip(cands, cols, titles, strict=True):
        have = _words(f"{f.label} {f.evidence.snippet}")
        parent = _section(title, placed, owns, heads) if title else None
        # heading by heading: one whose words the label had before this step (from the rules or from the
        # table model's grid) is not printed a second time beside a heading that is new
        fresh: dict[str, list[str]] = {"section": [], "column": []}
        for part, p in (*(("section", p) for p in (parent, title) if p), *(("column", p) for p in col)):
            if _words(p.text) - have:
                fresh[part].append(p.text)
        add = {"section": " › ".join(fresh["section"]), "column": " ".join(fresh["column"])}
        add = {k: v for k, v in add.items() if v}
        note: dict = dict(add)
        if add:
            note["label_rules"] = f.label
            label = f.label
            if "section" in add:
                label = f"{add['section']} › {label}"
            if "column" in add:
                label = f"{label} | {add['column']}"
            f.label = label[:300]
        unit = col[-1].unit if col else ""
        if unit and f.field == "amount" and not f.currency:
            if unit == "%":
                f.field = "rate_pct"
            else:
                f.currency = unit
            note["unit"] = unit
        if note:
            f.extra = {**f.extra, "vlm_context": note}
            changed += 1
    return changed


def apply(data: bytes, facts: list[Fact], pages: list[PageInfo]) -> int:
    """The whole step, called by ``parsers.extract``. Off (0 changes) unless PCE_VLM_CONTEXT is set."""
    m = mode()
    if m == "off":
        return 0
    url = (os.environ.get("PCE_VLM_CONTEXT_URL") or DEFAULT_URL) if m == "on" else None
    changed = 0
    for page in pages:
        if candidates(facts, page.number):
            changed += merge(facts, read_page(data, page, facts, url), page)
    return changed
