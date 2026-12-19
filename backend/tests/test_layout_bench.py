"""Layout bench scoring: line-to-label mapping and per-class counts (SC-5.37). No third-party data needed."""

from __future__ import annotations

from pce.evaluation.layout_bench import gold_class, half, metrics
from pce.extraction.layout import PageInfo


def _label(boxes: list[tuple[list[float], int]], w: float = 595.0, h: float = 842.0) -> dict:
    return {
        "meta": {"original_width": w, "original_height": h},
        "boxes": [b for b, _ in boxes],
        "cats": [c for _, c in boxes],
    }


def test_line_takes_the_class_of_the_smallest_box_holding_its_centre() -> None:
    page = PageInfo(1, 595.0, 842.0, "pdfplumber-text")
    # DocLayNet boxes are [x, y, w, h] on a 1025 x 1025 image stretched from the page
    sx, sy = 1025 / 595, 1025 / 842
    table = [50 * sx, 100 * sy, 400 * sx, 200 * sy]
    heading = [50 * sx, 100 * sy, 200 * sx, 15 * sy]
    label = _label([(table, 9), (heading, 8)])
    assert gold_class(page, (60, 102, 200, 112), label) == "heading"
    assert gold_class(page, (60, 200, 300, 210), label) == "table"
    assert gold_class(page, (60, 500, 300, 510), label) == "text"


def test_crop_box_offset_is_centred() -> None:
    page = PageInfo(1, 595.0, 842.0, "pdfplumber-text")
    label = _label([([0, 0, 1025, 100], 6)], w=575.0, h=822.0)  # labels drawn on a page 20 pt smaller
    assert gold_class(page, (20, 15, 300, 25), label) == "header/footer"


def test_metrics_count_recall_and_precision_per_class() -> None:
    pairs = [("table", "table"), ("table", "text"), ("text", "table"), ("heading", "heading")]
    m = metrics(pairs)
    assert m["table"]["recall"] == 0.5 and m["table"]["precision"] == 0.5
    assert m["heading"]["recall"] == 1.0
    assert m["header/footer"]["recall"] is None


def test_halves_split_by_document_not_page() -> None:
    assert half("NYSE_HIG_2001.pdf") == half("NYSE_HIG_2001.pdf")
    assert {half(f"doc-{k}.pdf") for k in range(20)} == {"dev", "held-out"}
