"""How the running server is doing, without an outside service (SC-11.46).

Response times and errors for the Server status page, and a watcher that reports a failed check or late backup
to the support chat (``pce.alerts``). Numbers and route templates only: never an id, a search text or
a name. Response times live in memory and start again with the server.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from statistics import median, quantiles

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import alerts
from .db import UploadJob, data_dir

SLOW_S = 3.0  # 95 of 100 answers should be faster
BACKUP_LATE = timedelta(hours=36)  # a nightly backup that missed one night
WATCH_EVERY_S = 15 * 60
REMIND_S = 24 * 3600
_times: deque[float] = deque(maxlen=2000)
_told: dict[str, float] = {}
log = logging.getLogger(__name__)


class Numbers(BaseModel):
    """``None``: nothing measured yet, which is not the same as zero."""

    response_s: float | None  # 95 of 100 answers were at least this fast
    errors_24h: int
    reading_s: float | None  # upload to values read, the middle one of the last 50 files
    backup_at: str | None


def answered(route: str, seconds: float) -> None:
    _times.append(seconds)
    if seconds > SLOW_S:
        log.warning("slow answer: %s took %.1f s", route, seconds)


def _errors_since(cutoff: str) -> int:
    path = data_dir() / "errors.jsonl"
    if not path.exists():
        return 0
    with path.open(encoding="utf-8") as f:
        return sum(1 for line in f if json.loads(line)["at"] >= cutoff)


def _last_backup() -> str | None:
    """``backup.sh`` writes the time here once a backup has passed its checks."""
    path = data_dir() / "last-backup"
    return path.read_text().strip() or None if path.exists() else None


def backup_late(now: datetime | None = None) -> bool:
    at = _last_backup()
    return at is None or (now or datetime.now(UTC)) - datetime.fromisoformat(at) > BACKUP_LATE


def numbers(db: Session) -> Numbers:
    seconds = list(_times)
    files = db.execute(
        select(UploadJob.created_at, UploadJob.updated_at)
        .where(UploadJob.status == "done")
        .order_by(UploadJob.id.desc())
        .limit(50)
    ).all()
    took = [(datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() for a, b in files]
    return Numbers(
        response_s=quantiles(seconds, n=20)[-1] if len(seconds) > 1 else None,
        errors_24h=_errors_since((datetime.now(UTC) - timedelta(days=1)).isoformat(timespec="seconds")),
        reading_s=median(took) if took else None,
        backup_at=_last_backup(),
    )


def check(readiness: Callable[[], dict[str, bool]], now: float | None = None) -> list[str]:
    """One message when something starts to fail, then one a day until it works again."""
    now = time.time() if now is None else now
    failing = {k for k, ok in readiness().items() if not ok}
    if _last_backup() and backup_late(datetime.fromtimestamp(now, UTC)):
        failing.add("backup")
    for k in set(_told) - failing:
        del _told[k]
    new = sorted(k for k in failing if now - _told.get(k, -REMIND_S) >= REMIND_S)
    for k in new:
        alerts.record("check failed", k, now=now)
        _told[k] = now
    return new


def watch(readiness: Callable[[], dict[str, bool]]) -> None:
    """Check in the background for as long as the server runs."""

    def run() -> None:
        while True:
            time.sleep(WATCH_EVERY_S)
            try:
                check(readiness)
            except Exception:
                log.exception("the server watcher failed")

    threading.Thread(target=run, daemon=True, name="watch").start()
