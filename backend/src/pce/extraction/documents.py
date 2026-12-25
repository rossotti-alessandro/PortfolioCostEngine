"""Read several uploaded documents at the same time (SC-5.20).

``extract`` has the signature of ``parsers.extract`` and returns the same result. With more than one
worker it runs in a pool of processes: born-digital reading (pdfplumber, finder, verify) is pure Python,
so threads would take turns on the GIL, and pdfium is not thread safe. Every worker shares one
Tesseract limit (``layout.ocr_slots``), so several scans at once never start more OCR processes than
cores, while a lone long scan still OCRs its pages on all of them (SC-5.11).

Workers: ``PCE_DOC_WORKERS``, else the CPU quota (``layout.ocr_workers``). One worker (Render free plan)
runs inline: no extra process, no extra memory.
"""

from __future__ import annotations

import multiprocessing
import os
import threading
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from concurrent.futures.process import BrokenProcessPool

from pce.errors import PceError

from . import layout
from .columns import Layout
from .models import DocType, ExtractionResult
from .parsers import extract as _extract

# SC-11.21: a document that takes longer is given up; normal files take seconds (50-page scan: 22 s).
READ_TIMEOUT_S = float(os.environ.get("PCE_READ_TIMEOUT_S", "900"))
_POOL: ProcessPoolExecutor | None = None
_POOL_LOCK = threading.Lock()


def doc_workers() -> int:
    env = os.environ.get("PCE_DOC_WORKERS")
    return max(1, int(env)) if env else layout.ocr_workers()


def _init_worker(slots: object) -> None:
    layout.use_ocr_slots(slots)  # type: ignore[arg-type]


def _pool() -> ProcessPoolExecutor:
    global _POOL
    with _POOL_LOCK:
        if _POOL is None:
            # spawn, not fork: the API process runs threads, and forking a threaded process can deadlock
            ctx = multiprocessing.get_context("spawn")
            n = doc_workers()
            slots = ctx.BoundedSemaphore(layout.ocr_workers())
            _POOL = ProcessPoolExecutor(n, mp_context=ctx, initializer=_init_worker, initargs=(slots,))
        return _POOL


class ReadTimeout(PceError, ValueError):
    """A document took longer than ``READ_TIMEOUT_S`` to read. A ValueError, so routes reject the file."""


def _stop_pool() -> None:
    """Kill the workers: a running task cannot be cancelled otherwise. Others in flight retry once."""
    global _POOL
    with _POOL_LOCK:
        pool, _POOL = _POOL, None
    if pool is not None:
        for p in list((pool._processes or {}).values()):  # no public way to stop a running task
            p.terminate()
        pool.shutdown(wait=False, cancel_futures=True)


def _run(
    filename: str, data: bytes, doc_type: DocType | None, layouts: Sequence[Layout]
) -> tuple[ExtractionResult, list[layout.PageInfo]]:
    try:
        return _pool().submit(_extract, filename, data, doc_type, layouts).result(timeout=READ_TIMEOUT_S)
    except FutureTimeout:
        _stop_pool()
        raise ReadTimeout(
            f"took longer than {READ_TIMEOUT_S / 60:.0f} minutes to read; split it or upload a clearer copy"
        ) from None


def extract(
    filename: str,
    data: bytes,
    doc_type: DocType | None = None,
    layouts: Sequence[Layout] = (),
) -> tuple[ExtractionResult, list[layout.PageInfo]]:
    if doc_workers() <= 1:
        return _extract(
            filename, data, doc_type, layouts
        )  # inline: bounded by the OCR page limit and the 200-page cap
    global _POOL
    try:
        return _run(filename, data, doc_type, layouts)
    except BrokenProcessPool:  # a worker died or was stopped: fresh pool, retry once
        with _POOL_LOCK:
            _POOL = None
        return _run(filename, data, doc_type, layouts)
