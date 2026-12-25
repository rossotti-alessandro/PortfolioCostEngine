"""Phone photos of paper documents to a clean PDF the OCR path can read (SC-9.8).

A camera picture is not a scan: the page is tilted in perspective, lies on a darker table, is lit
unevenly and is stored sideways, with or without an EXIF rotation flag. Each photo is turned upright, the
page's four corners are found (the page is the large four-sided region), the page is warped flat to A4
proportions, uneven lighting is divided out against a blurred copy of itself, and the result becomes
one PDF page.

Never fails on a hard photo: if no page outline is found, the whole picture is kept and only the lighting
is corrected, so OCR still sees every pixel. ``check_photo`` shows the person the cleaned page and says
when it will be read badly, while they still hold the paper (SC-8.59).
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import cv2  # comes with rapidocr, a base dependency
import numpy as np
from PIL import Image, ImageFilter, ImageOps

from . import layout

MAX_SIDE = 2600  # pixels on the long side after cleanup: ~300 dpi on A4, enough for OCR
A4_RATIO = 297 / 210
MIN_PAGE_SHARE = 0.25  # a page outline covering less of the picture is not trusted
MIN_PART = 0.05  # a bright part this large may be half a sheet cut by a shadow
MIN_FILL_SPLIT = 0.75  # share of its corners a sheet still fills with a shadow across it
MIN_FILL = 0.9  # a sheet fills its four corners; a page merged with a bright object beside it does not
# A photographed page lies on a darker background, so most of the picture's border is not paper. When most
# of it is paper, the picture is the page already (screenshot, cropped scan) and warping it to A4 would
# stretch the text and cut its edges (SC-16.7, found on FinTabNet tables).
MAX_BRIGHT_FRAME = 0.5

# Reading check, measured on SYNTHETIC pages photographed blurred, dark and from far away (SC-8.59): with a
# mean reading score of 0.985 or more, 92% of the words or better are read right; below 0.975, 85% or fewer.
MIN_READ_SCORE = 0.975
MIN_LINES = 3  # fewer lines of text: blank, or too blurred to find any
DARK_PAPER = 60  # brightness of the paper, 0 to 255
MIN_PAGE_PX = 700  # A4 width in the photo; below this small print is lost

Quad = list[tuple[float, float]]


def _otsu(gray: np.ndarray) -> int:
    hist = np.bincount(gray.ravel(), minlength=256).astype(float)
    total = gray.size
    cum, cum_mean = np.cumsum(hist), np.cumsum(hist * np.arange(256))
    w0 = cum / total
    w1 = 1 - w0
    with np.errstate(divide="ignore", invalid="ignore"):
        m0 = cum_mean / cum
        m1 = (cum_mean[-1] - cum_mean) / (total - cum)
        between = w0 * w1 * (m0 - m1) ** 2
    return int(np.nanargmax(between))


def page_corners(gray: Image.Image) -> Quad | None:
    """Top-left, top-right, bottom-right, bottom-left of the page, or None when unclear."""
    small = gray.copy()
    small.thumbnail((800, 800))
    a = np.asarray(small.filter(ImageFilter.GaussianBlur(2)))
    if a.min() == a.max():
        return None  # one flat tone: no page edge to find
    mask = a > _otsu(a)
    if mask.mean() < MIN_PAGE_SHARE or mask.mean() > 0.97:
        return None
    frame = np.concatenate([mask[0], mask[-1], mask[:, 0], mask[:, -1]])
    if frame.mean() > MAX_BRIGHT_FRAME:
        return None  # paper reaches the picture's edges: a screenshot or cropped scan, already the page
    best = _largest_page(mask.astype(np.uint8))
    if best is None:  # a bright object touches the sheet: follow the sheet's outline instead
        outline = cv2.dilate(cv2.Canny(a, 20, 60), np.ones((3, 3), np.uint8))
        best = _largest_page(outline)
    if best is None:
        return None
    k = gray.width / small.width
    s, d = best.sum(axis=1), best[:, 0] - best[:, 1]
    return [(float(x) * k, float(y) * k) for x, y in best[[s.argmin(), d.argmax(), s.argmax(), d.argmin()]]]


def _largest_page(mask: np.ndarray) -> np.ndarray | None:
    """Four corners of the sheet in a mask, or None when nothing fills its corners.

    A phone's shadow can split a sheet into two bright parts, so the large parts are tried together first;
    small ones (a lamp, a cup) are never part of it."""
    parts = [
        c
        for c in cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
        if cv2.contourArea(cv2.convexHull(c)) >= MIN_PART * mask.size
    ]
    if not parts:
        return None
    for group, fill in ((parts, MIN_FILL_SPLIT), ([max(parts, key=cv2.contourArea)], MIN_FILL)):
        quad = _four_corners(cv2.convexHull(np.concatenate(group)))
        if quad is None:
            continue
        area = cv2.contourArea(quad)
        if area >= MIN_PAGE_SHARE * mask.size and sum(map(cv2.contourArea, group)) >= fill * area:
            return quad
    return None


def _four_corners(hull: np.ndarray) -> np.ndarray | None:
    """The hull simplified until four corners are left."""
    around = cv2.arcLength(hull, True)
    for eps in (0.01, 0.02, 0.03, 0.05, 0.08):
        quad = cv2.approxPolyDP(hull, eps * around, True)
        if len(quad) <= 4:
            return quad[:, 0, :] if len(quad) == 4 else None
    return None


def perspective_coeffs(dst: list[tuple[float, float]], src: list[tuple[float, float]]) -> list[float]:
    """Coefficients Pillow's PERSPECTIVE transform needs: output pixel (dst) -> input pixel (src)."""
    rows = []
    for (x, y), (u, v) in zip(dst, src, strict=True):
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y])
    b = np.array([c for pt in src for c in pt], dtype=float)
    return list(np.linalg.solve(np.array(rows, dtype=float), b))


def _even_light(gray: Image.Image) -> Image.Image:
    """Divide by a heavily blurred copy: shadows and vignetting go, ink stays dark."""
    small = gray.resize((max(1, gray.width // 8), max(1, gray.height // 8)))
    bg = small.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(8)).resize(gray.size)
    a = np.asarray(gray, dtype=float)
    b = np.maximum(np.asarray(bg, dtype=float), 1.0)
    out = np.clip(a / b * 255.0, 0, 255).astype(np.uint8)
    return ImageOps.autocontrast(Image.fromarray(out), cutoff=1)


def _upright(data: bytes) -> Image.Image:
    return ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("L")


def clean_photo(data: bytes) -> Image.Image:
    """One photo (JPEG/PNG bytes) to an upright, flattened, evenly lit grayscale page."""
    gray = _upright(data)
    return _flatten(gray, page_corners(gray))


def _flatten(gray: Image.Image, corners: Quad | None) -> Image.Image:
    if corners:
        tl, tr, br, bl = corners
        width = max(np.hypot(tr[0] - tl[0], tr[1] - tl[1]), np.hypot(br[0] - bl[0], br[1] - bl[1]))
        portrait = width < max(np.hypot(bl[0] - tl[0], bl[1] - tl[1]), np.hypot(br[0] - tr[0], br[1] - tr[1]))
        w = (
            int(min(MAX_SIDE / A4_RATIO, max(width, 800)))
            if portrait
            else int(min(MAX_SIDE, max(width, 800)))
        )
        h = int(w * A4_RATIO) if portrait else int(w / A4_RATIO)
        coeffs = perspective_coeffs([(0, 0), (w, 0), (w, h), (0, h)], corners)
        gray = gray.transform((w, h), Image.Transform.PERSPECTIVE, coeffs, Image.Resampling.BICUBIC)
    elif max(gray.size) > MAX_SIDE:
        gray.thumbnail((MAX_SIDE, MAX_SIDE))
    return _not_upside_down(_text_horizontal(_even_light(gray)))


def _text_horizontal(page: Image.Image) -> Image.Image:
    """Turn a page whose text runs top to bottom (photo taken sideways, no EXIF flag) by 90 degrees.

    Lines of text make the ink profile across rows swing between line and gap; across columns it is
    flat. When the column profile swings more, the text is vertical. With RapidOCR the text boxes decide
    instead: most of them taller than wide means vertical text. A page that ends up upside down is
    righted next by ``_not_upside_down`` (SC-9.12).
    """
    small = page.copy()
    small.thumbnail((800, 800))
    a = np.asarray(small, dtype=float)
    if a.min() == a.max():  # one flat tone: nothing to tell
        return page
    ink = a < _otsu(a.astype(np.uint8))
    if ink.mean() < 0.005:
        return page
    if layout.ocr_engine() == "rapidocr":  # text boxes say it best; ink misjudges a near-empty page
        boxes = layout.rapid(np.asarray(small.convert("RGB")), use_cls=False, use_rec=False).boxes
        if boxes is not None and len(boxes) >= 3:  # a clear majority, or the ink decides
            b = np.asarray(boxes)
            wide = (np.hypot(*(b[:, 1] - b[:, 0]).T) > np.hypot(*(b[:, 3] - b[:, 0]).T)).mean()
            if wide >= 0.7 or wide <= 0.3:
                return page.rotate(90, expand=True) if wide <= 0.3 else page
    rows, cols = ink.mean(axis=1), ink.mean(axis=0)
    return page.rotate(90, expand=True) if cols.std() > 1.3 * rows.std() else page


def _not_upside_down(page: Image.Image) -> Image.Image:
    """Turn an upside-down page by 180 degrees.

    The OCR reader rights each upside-down line, but leaves the lines in reverse order with the amount
    before its label, which breaks every table row. Read a small copy both ways without that correction;
    upside-down text scores clearly lower (SC-9.12). Needs RapidOCR; without it the page is kept.
    """
    if layout.ocr_engine() != "rapidocr":
        return page
    small = page.copy()
    small.thumbnail((1000, 1000))
    a = np.asarray(small.convert("RGB"))

    def confidence(img: np.ndarray) -> float:
        scores = layout.rapid(np.ascontiguousarray(img), use_cls=False).scores or ()
        return sum(scores) / len(scores) if scores else 0.0

    return page.rotate(180) if confidence(a[::-1, ::-1]) > confidence(a) + 0.05 else page


@dataclass(frozen=True)
class CheckedPage:
    page: Image.Image
    corners: Quad | None  # fractions of the upright photo; None: the whole photo was kept
    problems: list[str]  # cut_off, unreadable, dark, far, blurred


def check_photo(data: bytes, corners: Quad | None = None, turn: int = 0) -> CheckedPage:
    """The cleaned page and what is wrong with the photo (SC-8.59).

    ``corners``: None finds the page, an empty list keeps the whole photo, four points (fractions of the
    upright photo) are the edges a person set. ``turn``: extra clockwise degrees a person asked for.
    """
    gray = _upright(data)
    w, h = gray.size
    quad = page_corners(gray) if corners is None else [(x * w, y * h) for x, y in corners] or None
    page = _flatten(gray, quad)
    if turn:
        page = page.rotate(-turn, expand=True)
    problems = ["cut_off"] if corners is None and quad and _cut_off(quad, w, h) else []
    reading = _reading_problem(gray, quad, page)
    return CheckedPage(
        page, [(x / w, y / h) for x, y in quad] if quad else None, problems + ([reading] if reading else [])
    )


def _cut_off(quad: Quad, w: int, h: int) -> bool:
    """A whole side of the page lies on the picture's edge: the paper went on outside the picture."""
    tl, tr, br, bl = quad
    dx, dy = 0.01 * w, 0.01 * h
    return (
        max(tl[1], tr[1]) <= dy
        or min(bl[1], br[1]) >= h - 1 - dy
        or max(tl[0], bl[0]) <= dx
        or min(tr[0], br[0]) >= w - 1 - dx
    )


def _reading_problem(gray: Image.Image, quad: Quad | None, page: Image.Image) -> str | None:
    """Read the page as the app will, and name the likeliest cause when the reader is unsure.

    Needs RapidOCR, whose scores follow the share of words read right; without it nothing is claimed."""
    if layout.ocr_engine() != "rapidocr":
        return None
    scores = layout.rapid(np.asarray(page.convert("RGB"))).scores or ()
    if len(scores) >= MIN_LINES and sum(scores) / len(scores) >= MIN_READ_SCORE:
        return None
    if np.percentile(np.asarray(gray), 90) < DARK_PAPER:
        return "dark"
    if quad:
        sides = [np.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(quad, quad[1:] + quad[:1], strict=True)]
        if min(sides) < MIN_PAGE_PX:
            return "far"
    return "unreadable" if len(scores) < MIN_LINES else "blurred"


def images_to_pdf(photos: list[bytes], cleaned: bool = False) -> bytes:
    """Several photos of one document, in order, to one PDF with a page per photo.

    ``cleaned``: the pages come from ``check_photo`` and are kept exactly as the person saw them."""
    if not photos:
        raise ValueError("no photos")
    pages = [Image.open(io.BytesIO(p)).convert("L") if cleaned else clean_photo(p) for p in photos]
    buf = io.BytesIO()
    # 8.27 in is the A4 width: the PDF page comes out A4-sized whatever the photo's pixel count.
    res = pages[0].width / (8.27 if pages[0].height >= pages[0].width else 11.69)
    pages[0].save(buf, "PDF", resolution=res, save_all=True, append_images=pages[1:])
    return buf.getvalue()
