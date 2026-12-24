"""Phone photos of paper pages into one PDF that the normal extraction path reads (SC-8.28).

Why a PDF: every later step (storage, OCR, evidence boxes, the PDF viewer) already works on PDFs, so a
photo becomes a scanned PDF and nothing downstream changes. The original photos are not kept.

This module only refuses what is no photo; the page cleanup (rotation, crop, deskew, lighting) is
``pce.extraction.photo`` (SC-9.8).
"""

from __future__ import annotations

import io

from PIL import Image, UnidentifiedImageError

from .errors import PceError
from .extraction.photo import images_to_pdf

IMAGE_TYPES = {"image/jpeg", "image/png"}
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}
MAX_PAGES = 30
MAX_PIXELS = 40_000_000  # a 40 MP photo is the most a phone sends; larger is a decompression bomb


class PhotoError(PceError):
    """A photo that cannot become a page."""


def _check(data: bytes) -> None:
    """Refuse a file that is no photo, is damaged or is too large."""
    try:
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > MAX_PIXELS:
                raise PhotoError("photo has too many pixels")
            im.load()
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise PhotoError("not a readable JPEG or PNG photo") from exc


def photos_to_pdf(pages: list[bytes]) -> bytes:
    """One PDF page per photo, in the given order."""
    if not pages:
        raise PhotoError("no photos")
    if len(pages) > MAX_PAGES:
        raise PhotoError(f"at most {MAX_PAGES} pages per scan")
    for p in pages:
        _check(p)
    return images_to_pdf(pages)
