"""SC-9.8: phone photos become an upright, flat, evenly lit PDF page. Pages are SYNTHETIC."""

from __future__ import annotations

import importlib.util
import io

import numpy as np
import pypdf
import pytest
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pce.extraction.photo import check_photo, clean_photo, images_to_pdf, page_corners, perspective_coeffs

NO_RAPIDOCR = importlib.util.find_spec("rapidocr") is None
needs_rapidocr = pytest.mark.skipif(NO_RAPIDOCR, reason="rapidocr extra not installed")


def _photo(angle: float = 0.0, exif_rotate: bool = False) -> bytes:
    """A white 'page' with black bars, tilted in perspective on a grey table, as JPEG."""
    page = Image.new("L", (420, 594), 255)
    d = ImageDraw.Draw(page)
    for y in range(60, 560, 40):
        d.rectangle([40, y, 380, y + 12], fill=0)
    table = Image.new("L", (700, 900), 90)
    table.paste(page, (140, 150))
    src = [(140, 150), (560, 150), (560, 744), (140, 744)]
    dst = [(170, 130), (540, 175), (575, 760), (120, 720)]
    img = table.transform((700, 900), Image.Transform.PERSPECTIVE, perspective_coeffs(src, dst), fillcolor=90)
    img = img.rotate(angle, fillcolor=90)
    buf = io.BytesIO()
    if exif_rotate:  # stored sideways with an EXIF "rotate 90" flag, as phones do
        exif = Image.Exif()
        exif[0x0112] = 6
        img.rotate(90, expand=True).save(buf, "JPEG", exif=exif)
    else:
        img.save(buf, "JPEG")
    return buf.getvalue()


def test_page_outline_is_found_and_flattened_to_a4_portrait() -> None:
    out = clean_photo(_photo())
    assert abs(out.height / out.width - 297 / 210) < 0.01
    a = np.asarray(out)
    assert a[: a.shape[0] // 20].mean() > 200  # the grey table is cropped away: the top edge is paper


def test_exif_rotation_is_applied() -> None:
    out = clean_photo(_photo(exif_rotate=True))
    assert out.height > out.width


def test_no_page_outline_keeps_the_whole_picture() -> None:
    flat = Image.new("L", (600, 800), 128)
    buf = io.BytesIO()
    flat.save(buf, "PNG")
    assert page_corners(flat) is None
    assert clean_photo(buf.getvalue()).size == (600, 800)


def test_picture_that_is_already_the_page_keeps_its_shape() -> None:
    """A screenshot or a cropped scan has no table around the paper: no warp to A4 (SC-16.7).

    Found by the FinTabNet benchmark: a 1104 x 315 table image was stretched to A4 landscape and lost its
    left edge, so row labels and figures were misread."""
    img = Image.new("L", (368, 105), 255)
    d = ImageDraw.Draw(img)
    for y in range(4, 100, 14):  # row labels on the left, two columns of figures on the right
        d.rectangle([2, y, 90, y + 7], fill=0)
        d.rectangle([260, y, 293, y + 7], fill=0)
        d.rectangle([320, y, 360, y + 7], fill=0)
    d.rectangle([0, 97, 40, 104], fill=0)  # a label touching the bottom-left corner
    for im in (img, img.resize((1104, 315))):
        buf = io.BytesIO()
        im.save(buf, "PNG")
        assert page_corners(im) is None
        assert clean_photo(buf.getvalue()).size == im.size


def test_several_photos_make_one_pdf_with_a_page_each() -> None:
    pdf = images_to_pdf([_photo(), _photo(2.0)])
    reader = pypdf.PdfReader(io.BytesIO(pdf))
    assert len(reader.pages) == 2
    w, h = (float(x) for x in reader.pages[0].mediabox.upper_right)
    assert abs(w - 595) < 3 and abs(h - 842) < 4  # A4 in points


def test_photo_taken_sideways_without_exif_flag_is_turned_so_text_runs_across() -> None:
    """SC-9.12: a landscape phone picture stored without a rotation flag read 0 of 15 holdings."""
    page = Image.new("L", (600, 850), 255)
    draw = ImageDraw.Draw(page)
    for y in range(60, 800, 22):
        draw.rectangle((40, y, 40 + (y * 7) % 400 + 120, y + 9), fill=0)  # text lines of varying length
    for turn in (90, 270):
        buf = io.BytesIO()
        page.rotate(turn, expand=True).save(buf, "PNG")
        out = clean_photo(buf.getvalue())
        assert out.size[1] > out.size[0], turn


@needs_rapidocr
def test_upside_down_photo_is_turned_back() -> None:
    """SC-9.12: the OCR reader rights each upside-down line but reverses the row order and the cells in a
    row, so an upside-down statement gave every holding a wrong value."""
    page = Image.new("L", (1000, 1400), 255)
    draw = ImageDraw.Draw(page)
    font = ImageFont.load_default(28)
    for i, y in enumerate(range(80, 1300, 60)):
        draw.text(
            (60, y), f"Synthetic Fund {i} Accumulation  CH00{i:02d}1234567  1'234.{i:02d}", font=font, fill=0
        )
    buf = io.BytesIO()
    page.rotate(180).save(buf, "PNG")
    out = np.asarray(clean_photo(buf.getvalue()).resize((100, 140)), dtype=float)
    ref = np.asarray(page.resize((100, 140)), dtype=float)
    assert np.abs(out - ref).mean() < np.abs(out[::-1, ::-1] - ref).mean()


@needs_rapidocr
def test_a_detection_only_call_does_not_switch_off_reading_for_later_calls() -> None:
    """SC-9.12: RapidOCR keeps the last call's switches; the orientation checks must not leak them."""
    from pce.extraction import layout

    page = Image.new("RGB", (600, 120), "white")
    ImageDraw.Draw(page).text((20, 40), "Custody fee 1'234.50", font=ImageFont.load_default(28), fill="black")
    a = np.asarray(page)
    layout.rapid(a, use_cls=False, use_rec=False)
    assert layout.rapid(a).txts


def test_page_edges_ignore_a_bright_object_on_the_table() -> None:
    """SC-8.59: the brightest corners of the whole picture were taken, so a lamp or a second sheet beside the
    page bent it."""
    im = Image.open(io.BytesIO(_photo()))
    alone = page_corners(im)
    ImageDraw.Draw(im).ellipse([620, 10, 690, 80], fill=255)
    beside = page_corners(im)
    assert alone and beside
    assert np.allclose(alone, beside, atol=4)


def test_a_shadow_across_the_page_does_not_halve_it() -> None:
    """SC-8.59: a dark shadow split the sheet into two bright parts and only the larger one was kept."""
    im = Image.open(io.BytesIO(_photo()))
    whole = page_corners(im)
    a = np.asarray(im).copy()
    a[:, 330:390] = a[:, 330:390] // 3
    split = page_corners(Image.fromarray(a))
    assert whole and split
    assert np.allclose(whole, split, atol=6)


def test_check_says_when_a_side_of_the_page_is_outside_the_picture() -> None:
    im = Image.open(io.BytesIO(_photo()))
    buf = io.BytesIO()
    im.crop((0, 260, 700, 900)).save(buf, "PNG")
    assert "cut_off" in check_photo(buf.getvalue()).problems
    assert "cut_off" not in check_photo(_photo()).problems


def test_check_uses_the_edges_and_the_turn_a_person_set() -> None:
    whole = check_photo(_photo(), corners=[])
    assert whole.corners is None and whole.page.size == (700, 900)
    half = [(0.2, 0.2), (0.7, 0.2), (0.7, 0.8), (0.2, 0.8)]
    set_by_hand = check_photo(_photo(), corners=half)
    assert np.allclose(set_by_hand.corners or [], half)
    w, h = set_by_hand.page.size
    assert check_photo(_photo(), corners=half, turn=90).page.size == (h, w)


@needs_rapidocr
def test_check_warns_about_a_page_the_reader_cannot_read() -> None:
    page = Image.new("L", (1000, 1400), 255)
    draw = ImageDraw.Draw(page)
    for i, y in enumerate(range(80, 1300, 60)):
        draw.text((60, y), f"Synthetic Fund {i}  1'234.{i:02d}", font=ImageFont.load_default(28), fill=0)

    def problems(im: Image.Image) -> list[str]:
        buf = io.BytesIO()
        im.save(buf, "PNG")
        return check_photo(buf.getvalue()).problems

    assert problems(page) == []
    assert problems(page.filter(ImageFilter.GaussianBlur(9)))
    dark = page.filter(ImageFilter.GaussianBlur(9)).point(lambda v: v // 8)
    assert problems(dark) == ["dark"]
