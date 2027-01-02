"""Scanned pages that lie on their side are turned before they are read (SC-5.102). SYNTHETIC."""

import io
from decimal import Decimal as D

import pytest
from PIL import Image, ImageDraw, ImageFont

from pce.extraction import turned
from pce.extraction.parsers import extract

NAMES = [f"{n} SYNTHETIC FUND" for n in ("ALPHA", "BETA", "GAMMA", "DELTA", "EPSILON", "ZETA")]
SCALE = 200 / 72


def _scan(turn: int) -> bytes:
    """A picture of a table, turned ``turn`` degrees counterclockwise, as the only thing on a page."""
    image = Image.new("RGB", (round(842 * SCALE), round(595 * SCALE)), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=10 * SCALE)

    def text(x: float, y: float, words: str, anchor: str = "la") -> None:
        draw.text((x * SCALE, y * SCALE), words, fill="black", font=font, anchor=anchor)

    text(60, 50, "Portfolio valuation as of 31.12.2025 in USD")
    text(60, 80, "Security")
    for x, title in ((400, "Quantity"), (560, "Price"), (740, "Market Value")):
        text(x, 80, title, "ra")
    for i, name in enumerate(NAMES):
        y = 110 + 24 * i
        text(60, y, name)
        for x, figure in ((400, f"{100 + i}.00"), (560, "12.50"), (740, f"{(100 + i) * 12.5:,.2f}")):
            text(x, y, figure, "ra")
    out = io.BytesIO()
    image.rotate(turn, expand=True).save(out, "PDF", resolution=200)
    return out.getvalue()


@pytest.mark.ocr
@pytest.mark.parametrize("turn", [90, 270])
def test_a_scan_on_its_side_is_read_and_the_evidence_stays_on_the_page(turn: int) -> None:
    result, pages = extract("synthetic.pdf", _scan(turn))
    held = [f for f in result.facts if f.kind == "position"]
    assert [D(f.value) for f in held] == [(100 + i) * D("12.5") for i in range(len(NAMES))]
    assert pages[0].height > pages[0].width
    for f in held:
        x0, y0, x1, y1 = f.evidence.bbox
        assert y1 - y0 > 400 and x1 - x0 < 30  # a line that runs along the page


@pytest.mark.ocr
def test_an_upright_scan_is_left_alone() -> None:
    data = _scan(0)
    assert turned.upright(data) == (data, {})
