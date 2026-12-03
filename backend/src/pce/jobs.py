"""Background reading of uploaded documents (SC-5.15): upload returns at once, threads read the files.

The queue is the ``upload_job`` table, so it survives a restart: on start, jobs left ``queued`` or
``running`` are submitted again. Threads, not processes: the heavy work already runs in the extraction
process pool (``extraction.documents``), so a thread here mostly waits on it. The work function is
injected by the API, which owns ingest; this module only schedules.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import UploadJob
from .extraction.documents import doc_workers

ACTIVE = ("queued", "running")

_pool: ThreadPoolExecutor | None = None
_lock = threading.Lock()


def _executor() -> ThreadPoolExecutor:
    global _pool
    with _lock:
        if _pool is None:
            _pool = ThreadPoolExecutor(max_workers=doc_workers(), thread_name_prefix="upload-job")
        return _pool


def submit(job_id: int, work: Callable[[int], None]) -> None:
    _executor().submit(work, job_id)


def resume(session: Session, work: Callable[[int], None]) -> int:
    """Submit every job a stopped server left unfinished. Returns how many."""
    active = select(UploadJob.id).where(UploadJob.status.in_(ACTIVE)).order_by(UploadJob.id)
    ids = list(session.scalars(active))
    for job_id in ids:
        submit(job_id, work)
    return len(ids)


def drain() -> None:
    """Wait for all submitted jobs (tests and shutdown). A new pool starts on the next submit."""
    global _pool
    with _lock:
        pool, _pool = _pool, None
    if pool:
        pool.shutdown(wait=True, cancel_futures=False)
