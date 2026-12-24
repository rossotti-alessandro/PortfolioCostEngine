"""GRID: from-scratch geometric context reader (no app rules).

Words -> lines -> cells (gap split) -> page columns (aligned text starts) -> for each fee figure:
row label (left cells, wrapped lines above), column headers (text cells above that overlap the figure's
column, up to two levels), section headings (numbered / bold / larger lines above). Label = headings +
row + column. A figure is "sure" only when it has a row label and, in a grid, a column header.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field
from itertools import pairwise

from . import layout
from .numbers import find_numbers, in_percent

RANGE = re.compile(r"\d[\d'’.,]*\s*(?:%|Mio\.?|Mrd\.?)?\s*[–\-—]\s*\d")
BAND_WORDS = re.compile(
    r"\b(bis|ab|über|ueber|uber|von|up to|from|over|above|below|to|da|fino|oltre|a partire|"
    r"jusqu|dès|des|de|à|au-delà|"
    r"plus de|more than|next|nächsten|weitere|first|ersten|prime|successivi|Mio|Mrd|million|millions|mn|m)\b",
    re.I,
)
ZERO_WORDS = re.compile(
    r"^(gebührenfrei|kostenlos|gratis|gratuit|gratuito|free|keine|aucun|nessuna|nil)$", re.I
)


@dataclass
class Cell:
    x0: float
    x1: float
    top: float
    bottom: float
    text: str
    size: float
    bold: bool
    line: int = -1
    nums: list = field(default_factory=list)

    @property
    def xc(self):
        return (self.x0 + self.x1) / 2


def _is_value_cell(c: Cell) -> bool:
    """A cell that is a figure (not a label or band): numbers with few words, no range."""
    t = c.text.strip()
    if not c.nums or RANGE.search(t):
        return False
    rest = t
    for n in c.nums:
        rest = rest.replace(n.text, " ")
    words = re.findall(r"[A-Za-zÀ-ÿ]{2,}", rest)
    words = [
        w
        for w in words
        if w.upper() not in ("CHF", "EUR", "USD", "GBP", "MIN", "MAX", "PRO", "PER", "P", "A")
        and w.lower()
        not in (
            "min",
            "max",
            "pro",
            "per",
            "je",
            "par",
            "p.a",
            "pa",
            "jährlich",
            "minimum",
            "maximum",
            "mind",
        )
    ]
    before = t[: c.nums[0].start]
    if (
        re.search(
            r"(?i)\b(on|of|for|auf|su|sur|di|du|von|für|pour|based|basis|investment|anlage|importo|amount|betrag)\b",
            before,
        )
        and not c.nums[0].is_rate
    ):
        return False
    if BAND_WORDS.search(rest) and not any(n.is_rate for n in c.nums):
        return False
    if words and all(not n.is_rate and not n.currency and not n.formatted for n in c.nums):
        return False  # "1 Jahr auf", "Art. 129": a plain integer with words is a label
    return len(words) <= 2


def _lines(page):
    words = page.extract_words(
        x_tolerance=1.5, y_tolerance=2, keep_blank_chars=False, extra_attrs=["size", "fontname", "upright"]
    )
    words = [w for w in words if w.get("upright", True)]  # rotated side labels read as letter soup
    words.sort(key=lambda w: (round(w["top"]), w["x0"]))
    lines: list[list[dict]] = []
    for w in sorted(words, key=lambda w: w["top"]):
        mid = (w["top"] + w["bottom"]) / 2
        for ln in lines[-6:]:
            lm = statistics.mean((x["top"] + x["bottom"]) / 2 for x in ln)
            if abs(lm - mid) < max(2.0, 0.35 * w["size"]):
                ln.append(w)
                break
        else:
            lines.append([w])
    out = []
    for ln in lines:
        ln.sort(key=lambda w: w["x0"])
        while ln and ln[0]["text"] in ("|", "¦"):
            ln.pop(0)
        if not ln:
            continue
        cells, cur = [], [ln[0]]
        for w in ln[1:]:
            gap = w["x0"] - cur[-1]["x1"] if cur else 0
            if w["text"] in ("|", "¦"):
                cells.append(cur)
                cur = []
                continue
            if not cur:
                cur = [w]
                continue
            if gap > max(4.5, 0.75 * w["size"]):
                cells.append(cur)
                cur = [w]
            else:
                cur.append(w)
        if cur:
            cells.append(cur)
        cells = [cw for cw in cells if cw]
        # a unit printed apart ("0.30   %", "12   EUR") or a lone "min."/"max." before a figure belongs to it
        merged = [cells[0]]
        for cw in cells[1:]:
            prev_t = " ".join(w["text"] for w in merged[-1])
            t = " ".join(w["text"] for w in cw)
            gap = cw[0]["x0"] - merged[-1][-1]["x1"]
            unit_next = re.fullmatch(r"(%|‰|bps?|p\.a\.|[A-Z]{3}(/\w+)?|€|\$|£)", t) and re.search(
                r"\d$", prev_t
            )
            prefix = re.fullmatch(
                r"(?i)(min\.?|max\.?|mind\.?|minimum|maximum|ab|da|dès|from|zzgl\.?|plus)", prev_t
            ) and re.match(r"[\d(]|[A-Z]{3}\s?\d", t)
            if gap < 80 and (unit_next or prefix):
                merged[-1] = merged[-1] + cw
            else:
                merged.append(cw)
        cells = merged
        row = []
        for cw in cells:
            text = " ".join(w["text"] for w in cw)
            row.append(
                Cell(
                    min(w["x0"] for w in cw),
                    max(w["x1"] for w in cw),
                    min(w["top"] for w in cw),
                    max(w["bottom"] for w in cw),
                    text,
                    statistics.median(w["size"] for w in cw),
                    all(
                        re.search(
                            r"bold|black|heavy|semi|demi|medium|-md\b|-bd\b|,b\b|-sb\b", w["fontname"].lower()
                        )
                        for w in cw
                    ),
                )
            )
        out.append(row)
    out.sort(key=lambda r: r[0].top)
    for i, r in enumerate(out):
        for c in r:
            c.line = i
            c.nums = find_numbers(_nofoot(c.text))
    return out


def _nofoot(t):
    """Footnote marks "(3)", "Kosten 2" after a word are not figures; keep string length for spans."""
    return re.sub(r"(?<=[A-Za-zÀ-ÿ.)])(\s?)\((\d{1,2})\)", lambda m: " " * len(m.group()), t)


def _split_value_cells(lines):
    """A cell like 'Zuschlag Ausland 0.10 %' is split into label part + value part when the figure ends it."""
    for row in lines:
        new = []
        for c in row:
            if c.nums and not _is_value_cell(c):
                last = c.nums[-1]
                head = c.text[: last.start].rstrip()
                tail = c.text[last.start :]
                if (
                    head
                    and last.end >= len(c.text.rstrip()) - 2
                    and not RANGE.search(c.text[max(0, last.start - 4) :])
                    and (last.is_rate or last.currency or last.formatted)
                    and not BAND_WORDS.search(head.split()[-1] if head.split() else "")
                ):
                    frac = len(head) / max(len(c.text), 1)
                    xs = c.x0 + (c.x1 - c.x0) * frac
                    a = Cell(
                        c.x0,
                        xs - 1,
                        c.top,
                        c.bottom,
                        head,
                        c.size,
                        c.bold,
                        c.line,
                        find_numbers(_nofoot(head)),
                    )
                    b = Cell(
                        xs, c.x1, c.top, c.bottom, tail, c.size, c.bold, c.line, find_numbers(_nofoot(tail))
                    )
                    new += [a, b]
                    continue
            new.append(c)
        row[:] = new
    return lines


def _body_size(lines):
    sizes = [c.size for r in lines for c in r for _ in range(len(c.text))]
    return statistics.median(sizes) if sizes else 9


def _page_columns(lines, width):
    """Left edges where text blocks start (page columns), from aligned non-numeric cell starts."""
    starts = {}
    for r in lines:
        for c in r:
            if not c.nums and len(c.text) > 3:
                k = round(c.x0 / 3) * 3
                starts.setdefault(k, set()).add(c.line)
    n = len(lines) or 1
    cols = [-1e9]
    for k, ls in sorted(starts.items()):
        lo, hi = min(ls), max(ls)
        cross = sum(1 for r in lines[lo : hi + 1] if any(c.x0 < k - 4 and c.x1 > k + 2 for c in r))
        heads = 0
        for r in lines[lo : hi + 1]:
            at = [c for c in r if abs(c.x0 - k) <= 3]
            left = [c for c in r if c.x1 < k - 2]
            if (
                at
                and len(left) <= 1
                and (at[0].bold or re.match(r"^\d+(\.\d+)*\.?\s+[A-Za-zÀ-ÿ]", at[0].text))
                and not at[0].nums
            ):
                heads += 1
        if (
            k > width * 0.3
            and len(ls) >= max(6, 0.15 * n)
            and (hi - lo) > 0.3 * n
            and cross <= 0.04 * (hi - lo + 1)
            and heads
        ):
            if all(abs(k - x) > width * 0.2 for x in cols):
                cols.append(k - 2)
    return sorted(cols)


def _col_of(x, cols):
    return max(i for i, c in enumerate(cols) if x >= c - 1)


def _is_heading(row, body, cols, pc=None):
    if pc is not None:
        row = [d for d in row if _col_of(d.x0, cols) == pc]
    if len(row) != 1:
        return False
    c = row[0]
    t = c.text.strip()
    if c.nums and not re.match(r"^\d+(\.\d+)*\.?\s+\D", t):
        if (
            any(n.is_rate or n.currency or n.formatted for n in c.nums)
            or len(re.findall(r"[A-Za-zÀ-ÿ]{3,}", t)) < 3
        ):
            return False
    if len(t) > 90 or len(t) < 3:
        return False
    return (
        bool(re.match(r"^(\d+(\.\d+)*\.?|[ivxIVX]{1,4}\)|[a-zA-Z]\))\s+[A-Za-zÀ-ÿ]", t))
        or c.bold
        or c.size > body * 1.12
        or (t.isupper() and len(t) > 4)
    )


def _strong_heading(row, body, cols, pc):
    if not _is_heading(row, body, cols, pc):
        return False
    c = next(d for d in row if _col_of(d.x0, cols) == pc)
    t = c.text.strip()
    return (
        bool(re.match(r"^\d+(\.\d+)*\.?\s+[A-Za-zÀ-ÿ]", t))
        or c.size > body * 1.12
        or (t.isupper() and len(t) > 4)
    )


def _level(c, body):
    m = re.match(r"^(\d+(?:\.\d+)*)", c.text.strip())
    if m:
        return m.group(1).count(".") + 1
    return 0 if c.size > body * 1.3 else 1 if c.size > body * 1.1 else 2


def _block(lines, li, pc, cols, body, lh):
    """Table block around value line li: (first line, first value line)."""

    def incol(k):
        return [d for d in lines[k] if _col_of(d.x0, cols) == pc]

    def has_val(k):
        return any(d.nums and _is_value_cell(d) for d in incol(k))

    b, fv = li, li
    vx = min((d.x0 for d in incol(li) if d.nums and _is_value_cell(d)), default=1e9)
    header_seen = False
    k = li - 1
    while k >= 0:
        cs = incol(k)
        if not cs:
            k -= 1
            continue
        if lines[b][0].top - cs[0].bottom > 2.2 * lh or _strong_heading(lines[k], body, cols, pc):
            break
        if has_val(k):
            if header_seen:
                break  # header lines already met: a value line above them is another table
            b = fv = k
            vx = min([vx] + [d.x0 for d in cs if d.nums and _is_value_cell(d)])
        elif all(len(d.text) <= 45 for d in cs):
            b = k
            if any(d.x1 > vx - 3 for d in cs):
                header_seen = True
        else:
            break
        k -= 1
    return b, fv


def page_lines(pdf_path, page_no=1):
    """The page's lines of cells and its width: the slow part of ``run_page``."""
    with layout.open_plumber(pdf_path) as pdf:
        page = pdf.pages[page_no - 1]
        return _split_value_cells(_lines(page)), page.width


def run_page(pdf_path, page_no=1, parsed=None):
    """Figures on one page. ``parsed``: ``page_lines`` of that page, when the caller has them."""
    lines, width = parsed or page_lines(pdf_path, page_no)
    body = _body_size(lines)
    cols = _page_columns(lines, width)
    lh = body * 1.6
    out = []
    for li, row in enumerate(lines):
        vals = [c for c in row if c.nums and _is_value_cell(c)]
        for c in vals:
            pc = _col_of(c.x0, cols)
            same_col = lambda d, pc=pc: _col_of(d.x0, cols) == pc  # noqa: E731
            # row label: cells left of the figure in the same page column, back to the previous figure
            left = [d for d in row if d.x1 <= c.x0 + 1 and same_col(d)]
            lab = []
            for d in reversed(left):
                if d.nums and _is_value_cell(d):
                    if lab:
                        break
                    continue
                lab.insert(0, d.text)
            label_x0 = min((d.x0 for d in left if not (d.nums and _is_value_cell(d))), default=None)
            # wrapped label lines above: text-only lines just above, at the label's left edge
            if label_x0 is not None:
                k, prev_top = li - 1, row[0].top
                while k >= 0 and len(lab) < 6:
                    r2 = [d for d in lines[k] if same_col(d) and d.x1 < c.x0 - 2]
                    if (
                        not r2
                        or prev_top - r2[0].bottom > lh * 0.7
                        or any(d.nums and _is_value_cell(d) for d in lines[k] if same_col(d))
                    ):
                        break
                    if _is_heading(lines[k], body, cols, pc) or abs(r2[0].x0 - label_x0) > 25:
                        break
                    lab.insert(0, " ".join(d.text for d in r2))
                    prev_top = r2[0].top
                    k -= 1
            # continuation lines below ("(Reduction in Yield," / "pro Jahr in %"): lower-case, bracket, unit
            if label_x0 is not None:
                first_vx = min(d.x0 for d in row if d.nums and _is_value_cell(d) and same_col(d))
                nxt = next(
                    (
                        k
                        for k in range(li + 1, min(len(lines), li + 12))
                        if any(d.nums and _is_value_cell(d) for d in lines[k] if same_col(d))
                    ),
                    None,
                )
                k, prev_bottom, prev_t = li + 1, row[0].bottom, lab[-1] if lab else ""
                while k < len(lines) and k <= li + 4 and (nxt is None or k < nxt):
                    r2 = [d for d in lines[k] if same_col(d) and d.x1 < first_vx - 2]
                    if not r2 or r2[0].top - prev_bottom > lh * 0.9:
                        break
                    t = " ".join(d.text for d in r2)
                    closer = (
                        nxt is not None
                        and any(
                            d.x1 < first_vx - 2 and not (d.nums and _is_value_cell(d))
                            for d in lines[nxt]
                            if same_col(d)
                        )
                        and (r2[0].top - row[0].bottom) < (lines[nxt][0].top - r2[0].bottom)
                        and abs(r2[0].x0 - label_x0) < 25
                    )
                    if not (
                        closer
                        or t[:1].islower()
                        or t[:1] in "(-–"
                        or prev_t.rstrip().endswith((",", "(", "-", "/"))
                        or re.search(
                            r"(?i)\bin\s*(%|chf|eur|usd)|p\.\s?a\.|pro jahr|per year|per annum|l'anno|par an",
                            t,
                        )
                    ):
                        break
                    lab.append(t)
                    prev_bottom, prev_t = r2[0].bottom, t
                    k += 1
            # row label above when the figure's row has no text (grid continuation)
            if not lab:
                for k in range(li - 1, max(-1, li - 4), -1):
                    r2 = [
                        d
                        for d in lines[k]
                        if same_col(d) and d.x1 < c.x0 - 2 and not (d.nums and _is_value_cell(d))
                    ]
                    if r2:
                        lab = [" ".join(d.text for d in r2)]
                        break
            b0, fv = _block(lines, li, pc, cols, body, lh)
            # carry group labels down: label columns of the block left of this row's label
            lcols = []
            for k in range(fv, li + 1):
                fvx = min(
                    (d.x0 for d in lines[k] if same_col(d) and d.nums and _is_value_cell(d)), default=None
                )
                if fvx is None:
                    continue
                for d in lines[k]:
                    if same_col(d) and d.x1 < fvx and not (d.nums and _is_value_cell(d)):
                        if all(abs(d.x0 - x) > 6 for x in lcols):
                            lcols.append(d.x0)
            limit = label_x0 if label_x0 is not None else c.x0
            carried = []
            for lc in sorted(lcols):
                if lc >= limit - 6:
                    continue
                for k in range(li - 1, fv - 1, -1):
                    hit = [
                        d
                        for d in lines[k]
                        if same_col(d) and abs(d.x0 - lc) <= 6 and not (d.nums and _is_value_cell(d))
                    ]
                    if hit:
                        carried.append(hit[0])
                        break
            lab = [d.text for d in carried] + lab
            label_cells = carried + [d for d in left if not (d.nums and _is_value_cell(d))]
            # column headers: text cells above overlapping the figure's x-span
            n_vals = len(vals)
            if fv > b0:
                hdr_cells = []
                for k in range(b0, fv):
                    for d in lines[k]:
                        if not same_col(d):
                            continue
                        for t in label_cells:
                            if d.x0 < t.x1 + 2 and d.x1 > t.x0 - 2 and d not in hdr_cells:
                                hdr_cells.append(d)
                # the figure's own column: walk header lines upward, nearest cell, re-anchoring on each pick
                anchor = c
                lab_right = max((d.x1 for d in label_cells), default=-1)
                for k in range(fv - 1, b0 - 1, -1):
                    cand = [
                        d for d in lines[k] if same_col(d) and d.x0 > lab_right - 2 and d not in hdr_cells
                    ]
                    if not cand:
                        continue
                    ov = [d for d in cand if d.x0 < anchor.x1 + 2 and d.x1 > anchor.x0 - 2]
                    if ov:
                        pick = max(ov, key=lambda d: min(d.x1, anchor.x1) - max(d.x0, anchor.x0))
                    else:
                        pick = min(cand, key=lambda d: abs(d.xc - anchor.xc))
                        xs = sorted(d.xc for d in cand)
                        pitch = min((b - a for a, b in pairwise(xs)), default=200)
                        if abs(pick.xc - anchor.xc) > max(0.6 * pitch, 25) and len(cand) > 1:
                            continue
                        if len(cand) == 1 and abs(pick.xc - anchor.xc) > 120 and (pick.x1 - pick.x0) < 150:
                            continue
                    hdr_cells.append(pick)
                    anchor = pick
                hdr_cells.sort(key=lambda d: (d.top, d.x0))
            else:
                hdr_cells = None
            heads = []
            k = li - 1
            gap_lines = 0
            while k >= 0 and len(heads) < 3 and gap_lines < 25:
                over = [d for d in lines[k] if same_col(d) and d.x0 < c.x1 + 2 and d.x1 > c.x0 - 2]
                if _is_heading(lines[k], body, cols, pc):
                    break
                if over:
                    d = over[0]
                    if len(d.text) > 45 and not (d.nums and _is_value_cell(d)):
                        break
                    if not (d.nums and _is_value_cell(d)):
                        if d.x0 > (label_x0 or 0) + 15 or n_vals > 1:
                            heads.insert(0, d.text)
                    elif heads:
                        break
                elif heads:
                    break
                gap_lines += 1
                k -= 1
            # section headings above (nearest per level, up to 3)
            hd, seen_lv = [], set()
            for k in range(li - 1, -1, -1):
                if _is_heading(lines[k], body, cols, pc):
                    hc = next(d for d in lines[k] if same_col(d))
                    lv = _level(hc, body)
                    if all(lv < s for s in seen_lv) or not seen_lv:
                        hd.insert(0, hc.text)
                        seen_lv.add(lv)
                        if lv == 0 or len(hd) >= 3:
                            break
            if hdr_cells is not None:
                heads = [d.text for d in hdr_cells]
            hdr_text = " ".join(heads)
            for n in c.nums:
                if n.value is None:
                    continue
                lab_ccy = re.search(r"\b(CHF|EUR|USD|GBP)\b|€|\$", " ".join(lab))
                rate = n.is_rate or (
                    not n.currency
                    and not lab_ccy
                    and re.search(r"%|in\s*%|\(%\)|‰", hdr_text + " " + " ".join(lab)) is not None
                )
                ccy = n.currency or next(
                    (
                        m.group(0)
                        for m in re.finditer(r"\b(CHF|EUR|USD|GBP)\b", " ".join(lab) + " " + hdr_text)
                    ),
                    None,
                )
                if not ccy:
                    ccy = next(
                        (m.group(0) for m in re.finditer(r"\b(CHF|EUR|USD|GBP)\b", " ".join(hd))), None
                    )
                if not rate and not n.currency and not n.formatted and not ccy and n_vals < 3:
                    continue  # bare integer: page numbers, counts, footnotes
                own = re.sub(
                    r"\s+", " ", re.sub(r"[\d'’.,%‰()+\-–]+|\b(CHF|EUR|USD|GBP)\b", " ", c.text)
                ).strip()
                label = " ".join(hd + lab + heads + ([own] if re.search(r"[A-Za-zÀ-ÿ]{2,}", own) else []))
                sure = bool(lab) and (n_vals == 1 or bool(heads))
                out.append(
                    {
                        "value": str(abs(in_percent(n.value, n.unit))),
                        "rate": bool(rate),
                        "label": label,
                        "currency": ccy,
                        "bbox": [c.x0, c.top, c.x1, c.bottom],
                        "sure": sure,
                        "feat": {
                            "prose": 0,
                            "n_vals": n_vals,
                            "lab": len(lab),
                            "heads": len(heads),
                            "hd": len(hd),
                            "carried": len(carried),
                            "rate": int(bool(rate)),
                            "printed_unit": int(bool(n.is_rate or n.currency)),
                            "formatted": int(n.formatted),
                            "ccy": int(bool(ccy)),
                            "cols": len(cols),
                            "block": li - b0,
                            "hdr_block": int(fv > b0),
                            "lab_words": len(" ".join(lab).split()),
                            "own": int(bool(own)),
                            "nnum": len(c.nums),
                            "zero": int(n.value == 0),
                        },
                        "snippet": " ".join(d.text for d in row),
                    }
                )
        # figures in prose / label cells: rates and currency amounts inside text (not bands)
        for c in row:
            if not c.nums or _is_value_cell(c):
                continue
            pc = _col_of(c.x0, cols)
            for n in c.nums:
                pre = c.text[max(0, n.start - 14) : n.start]
                post = c.text[n.end : n.end + 3]
                if (
                    not (n.is_rate or n.currency)
                    or BAND_WORDS.search(pre.split()[-1] if pre.split() else "")
                    or re.match(r"\s*[–\-—]\s*\d", post)
                    or re.search(r"\d\s*[–\-—]\s*$", pre)
                ):
                    continue
                ctx = [d.text for d in row if _col_of(d.x0, cols) == pc]
                if li > 0:
                    ctx = [d.text for d in lines[li - 1] if _col_of(d.x0, cols) == pc] + ctx
                hd = []
                for k in range(li - 1, -1, -1):
                    if _is_heading(lines[k], body, cols, pc):
                        hd.insert(0, next(d for d in lines[k] if _col_of(d.x0, cols) == pc).text)
                        if len(hd) >= 2:
                            break
                out.append(
                    {
                        "value": str(abs(in_percent(n.value, n.unit))),
                        "rate": n.is_rate,
                        "label": " ".join(hd + ctx),
                        "currency": n.currency,
                        "bbox": [c.x0, c.top, c.x1, c.bottom],
                        "sure": False,
                        "feat": {
                            "prose": 1,
                            "n_vals": 0,
                            "lab": len(ctx),
                            "heads": 0,
                            "hd": len(hd),
                            "carried": 0,
                            "rate": int(n.is_rate),
                            "printed_unit": int(bool(n.is_rate or n.currency)),
                            "formatted": int(n.formatted),
                            "ccy": int(bool(n.currency)),
                            "cols": len(cols),
                            "block": 0,
                            "hdr_block": 0,
                            "lab_words": len(" ".join(ctx).split()),
                            "own": 0,
                            "nnum": len(c.nums),
                            "zero": int(n.value == 0),
                        },
                        "snippet": c.text,
                    }
                )
    return out


def run(unit):
    return run_page(str(unit.pdf), 1)
