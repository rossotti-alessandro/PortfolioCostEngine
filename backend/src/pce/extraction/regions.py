"""Page regions from a local vision model: tables, headings, running heads, text blocks (SC-5.38).

The Docling layout model **heron** (RT-DETRv2, IBM, Apache-2.0) looks at the rendered page, the way a
person does, and draws boxes: table, section header, title, page header, page footer, text, list item,
picture, caption, footnote, key-value region. On 439 held-out human-labelled annual-report pages it found
91% of table lines at 97% precision, against 73% / 88% for page geometry alone (DOCUMENT_STRUCTURE.md).

It runs on the machine as ONNX (``docling-project/docling-layout-heron-onnx``, 171 MB, pre- and post-
processing inside the graph) through onnxruntime on CPU: about 0.65 s per page. No page, text or image
leaves the machine; the weights are fetched once when the image is built (Dockerfile), never at run
time. Without onnxruntime or the weights, ``available()`` is False and
``structure.build`` falls back to geometry.
"""

from __future__ import annotations

import importlib.util
import os
import threading
from dataclasses import dataclass
from pathlib import Path

import pypdfium2

from .layout import _PDFIUM_LOCK, _memory_limit_mb, open_pdfium

MODEL_REPO = "docling-project/docling-layout-heron-onnx"
MODEL_REVISION = "40bde044036bb181c130ddf6c51792187268748f"  # pinned; the Dockerfile fetches this one
MIN_MEMORY_MB = 1000  # measured 17 Dec: a process reading with the model peaks at ~590 MB
DEFAULT_DIR = Path(__file__).resolve().parents[4] / "var" / "models" / "docling-layout-heron-onnx"
SIDE = 640  # the model's input size; the graph resizes boxes back to the size it is told
THRESHOLD = 0.5
RENDER_SCALE = 1.5  # ~108 dpi: the model sees a 640 px image, more pixels only cost time
LABELS = {
    0: "caption",
    1: "footnote",
    2: "formula",
    3: "list_item",
    4: "page_footer",
    5: "page_header",
    6: "picture",
    7: "section_header",
    8: "table",
    9: "text",
    10: "title",
    11: "document_index",
    12: "code",
    13: "checkbox_selected",
    14: "checkbox_unselected",
    15: "form",
    16: "key_value_region",
}
_SESSION = None
_SESSION_LOCK = threading.Lock()


@dataclass(frozen=True)
class Region:
    kind: str  # one of LABELS
    bbox: tuple[float, float, float, float]  # PDF points, origin top-left
    score: float


def model_path() -> Path:
    return Path(os.environ.get("PCE_LAYOUT_MODEL", DEFAULT_DIR / "model.onnx"))


def available() -> bool:
    """onnxruntime installed, the weights on disk and at least 1 GB of memory. ``PCE_LAYOUT_MODEL=off``
    turns it off."""
    if os.environ.get("PCE_LAYOUT_MODEL") == "off":
        return False
    limit = _memory_limit_mb()
    if limit is not None and limit < MIN_MEMORY_MB:
        return False  # a 512 MB box would be OOM-killed: geometry alone there
    return importlib.util.find_spec("onnxruntime") is not None and model_path().is_file()


def _session():
    global _SESSION
    with _SESSION_LOCK:
        if _SESSION is None:
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = max(1, min(4, os.cpu_count() or 1))
            _SESSION = ort.InferenceSession(str(model_path()), opts, providers=["CPUExecutionProvider"])
        return _SESSION


def detect(pdf: pypdfium2.PdfDocument, index: int) -> list[Region]:
    """Regions of one page, in PDF points."""
    import numpy as np
    from PIL import Image

    with _PDFIUM_LOCK:
        img = pdf[index].render(scale=RENDER_SCALE).to_pil().convert("RGB")
    w, h = img.size
    x = np.asarray(img.resize((SIDE, SIDE), Image.BILINEAR)).transpose(2, 0, 1)[None]
    labels, boxes, scores = _session().run(
        None, {"images": x, "orig_target_sizes": np.array([[w, h]], dtype=np.int64)}
    )
    out = []
    for lab, box, score in zip(labels[0], boxes[0], scores[0], strict=True):
        if score >= THRESHOLD:
            x0, y0, x1, y1 = (float(v) / RENDER_SCALE for v in box)
            out.append(Region(LABELS.get(int(lab), "text"), (x0, y0, x1, y1), round(float(score), 3)))
    return out


def detect_pdf(data: bytes, max_pages: int = 200) -> dict[int, list[Region]]:
    """Regions of every page (1-based page number -> regions)."""
    pdf = open_pdfium(data)
    try:
        return {i + 1: detect(pdf, i) for i in range(min(len(pdf), max_pages))}
    finally:
        pdf.close()


if __name__ == "__main__":
    print("available" if available() else f"not available: needs onnxruntime and {model_path()}")
