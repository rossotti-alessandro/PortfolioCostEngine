"""Pages whose text is printed sideways: a wide table on an upright page (SC-5.95), also scanned (SC-5.102).

Such a page is read from a copy of the file in which it is turned upright, so that every step sees plain
rows. At the end the boxes go back to the page as shown: the evidence points at the original file."""

from __future__ import annotations

import io
import logging
import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import replace

import numpy as np
import pypdfium2
import pypdfium2.raw as pdfium_c

from . import layout
from .layout import _PDFIUM_LOCK, MIN_TEXT_CHARS, PageInfo
from .models import Fact

log = logging.getLogger(__name__)

SAMPLE = 400  # characters of a page that show how its text stands
LEAST = 100  # fewer are a label beside a chart
MOST = 0.8  # share of them that must stand the same way

SCAN_SIDE = 800  # pixels: enough to find the lines of a scanned page
READ_SIDE = 1600  # enough to tell text from text upside down
SCAN_LEAST = 10  # lines found on a scan; fewer say nothing
TALL = 0.7  # share of them that must stand on end

Box = Sequence[float]


def _turn(page: pypdfium2.PdfPage) -> int:
    """How far clockwise the page must be turned for its text to read from left to right: 0, 90 or 270."""
    text = page.get_textpage()
    try:
        count = text.count_chars()
        ways: Counter[int] = Counter()
        step = max(1, count // SAMPLE)
        for i in range(0, count, step):
            if pdfium_c.FPDFText_GetUnicode(text, i) > 32:
                angle = math.degrees(pdfium_c.FPDFText_GetCharAngle(text, i))
                ways[round(angle / 90) * 90 % 360] += 1
    finally:
        text.close()
    printed = ways.total() * step  # a scan may carry nothing but blanks and line ends (SC-5.107)
    if printed < MIN_TEXT_CHARS:
        return _scan_turn(page)
    way, same = next(iter(ways.most_common(1)), (0, 0))
    if printed < LEAST or same < MOST * ways.total():
        return 0
    turn = (360 - way - page.get_rotation()) % 360
    return turn if turn in (90, 270) else 0


def _scan_turn(page: pypdfium2.PdfPage) -> int:
    """The same for a scanned page, which has no characters to ask: lines of text taller than wide stand on
    end, and the way in which the reader is surer of the words is up. Needs RapidOCR."""
    if layout.ocr_engine() != "rapidocr":
        return 0

    def drawn(side: int) -> np.ndarray:
        return np.asarray(page.render(scale=side / max(page.get_size())).to_pil().convert("RGB"))

    boxes = layout.rapid(drawn(SCAN_SIDE), use_rec=False).boxes
    if boxes is None or len(boxes) < SCAN_LEAST:
        return 0
    b = np.asarray(boxes)
    tall = np.hypot(*(b[:, 3] - b[:, 0]).T) > np.hypot(*(b[:, 1] - b[:, 0]).T)
    if tall.mean() < TALL:
        return 0
    image = drawn(READ_SIDE)

    def sure(quarters: int) -> float:
        scores = layout.rapid(np.ascontiguousarray(np.rot90(image, quarters))).scores or ()
        return sum(scores) / len(scores) if scores else 0.0

    return 90 if sure(-1) > sure(1) else 270  # numpy turns counterclockwise


def upright(data: bytes) -> tuple[bytes, dict[int, int]]:
    """``data`` with its sideways pages turned upright, and which pages (from 1) were turned how far."""
    with _PDFIUM_LOCK:
        try:
            pdf = pypdfium2.PdfDocument(data)
        except pypdfium2.PdfiumError:
            return data, {}  # the reader says what is wrong with the file
        try:
            turns: dict[int, int] = {}
            for i in range(len(pdf)):
                page = pdf[i]
                if turn := _turn(page):
                    turns[i + 1] = turn
                    page.set_rotation((page.get_rotation() + turn) % 360)
                page.close()
            if not turns:
                return data, {}
            out = io.BytesIO()
            pdf.save(out)
            return out.getvalue(), turns
        finally:
            pdf.close()


def _back(box: Box, turn: int, width: float, height: float) -> tuple[float, float, float, float]:
    """A box on the turned page of this size, on the page as it is shown."""
    x0, y0, x1, y1 = box
    if turn == 90:
        return y0, round(width - x1, 2), y1, round(width - x0, 2)
    return round(height - y1, 2), x0, round(height - y0, 2), x1


def _boxes_back(value: object, turn: int, width: float, height: float) -> object:
    """``value`` with every box under a name that ends in "bbox" put back."""
    if isinstance(value, dict):
        return {
            k: list(_back(v, turn, width, height))
            if str(k).endswith("bbox") and isinstance(v, (list, tuple)) and len(v) == 4
            else _boxes_back(v, turn, width, height)
            for k, v in value.items()
        }
    return [_boxes_back(v, turn, width, height) for v in value] if isinstance(value, list) else value


def restore(facts: list[Fact], pages: list[PageInfo], turns: dict[int, int]) -> list[PageInfo]:
    """Puts the boxes of ``facts`` back on the pages as shown, and returns these pages likewise."""
    size = {p.number: (p.width, p.height) for p in pages}
    for f in facts:
        turn = turns.get(f.evidence.page or 0) if f.evidence else None
        if not turn:
            continue
        width, height = size[f.evidence.page]
        if f.evidence.bbox:
            f.evidence.bbox = list(_back(f.evidence.bbox, turn, width, height))
        f.evidence.page_width, f.evidence.page_height = height, width
        f.extra = _boxes_back(f.extra, turn, width, height)
    return [_page_back(p, turns[p.number]) if p.number in turns else p for p in pages]


def _page_back(p: PageInfo, turn: int) -> PageInfo:
    def back(box: Box) -> tuple[float, float, float, float]:
        return _back(box, turn, p.width, p.height)

    lines = [
        replace(
            ln,
            cells=[
                replace(c, bbox=back(c.bbox), words=[(at, back(b)) for at, b in c.words]) for c in ln.cells
            ],
        )
        for ln in p.lines
    ]
    drawn = [(back(box), [back(c) for c in cells if c]) for box, cells in p.drawn]
    return replace(p, width=p.height, height=p.width, lines=lines, drawn=drawn)
