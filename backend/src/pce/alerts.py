"""Error alerts (SC-11.20): every server error goes to ``var/errors.jsonl`` and optionally a chat webhook.

What is recorded is the error kind, the route template and the exception type: never request bodies,
document text, file names or exception messages, which can quote client data. The webhook
(``PCE_ALERT_WEBHOOK``: Teams, Slack, Google Chat or ntfy, anything that takes ``{"text": ...}``) goes through
``pce.egress``, so its host is the only extra destination and the PII block still scans each message.
One message per kind per ``COOLDOWN_S``; repeats in between are counted and reported with the next one.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from datetime import UTC, datetime
from urllib.parse import urlsplit

from . import egress
from .db import data_dir

COOLDOWN_S = 15 * 60
log = logging.getLogger(__name__)
_lock = threading.Lock()
_last_sent: dict[str, float] = {}
_held: dict[str, int] = {}


def webhook() -> str | None:
    url = os.environ.get("PCE_ALERT_WEBHOOK", "").strip()
    return url if url.startswith("https://") else None


def _send(text: str) -> None:
    url = webhook()
    if not url:
        return
    host = urlsplit(url).hostname or ""
    try:
        with egress.client(extra_hosts=frozenset({host}), timeout=10) as c:
            c.post(url, json={"text": text})
    except Exception as exc:  # an alert that cannot go out must never break the request
        log.warning("alert not sent: %s", type(exc).__name__)


def record(kind: str, where: str, error_type: str = "", now: float | None = None) -> bool:
    """Log one error. Returns True when a webhook message went out (or would, with no webhook set)."""
    now = time.time() if now is None else now
    line = {
        "at": datetime.fromtimestamp(now, UTC).isoformat(timespec="seconds"),
        "kind": kind,
        "where": where,
        "error": error_type,
    }
    with _lock:
        path = data_dir() / "errors.jsonl"
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(line) + "\n")
        key = f"{kind}:{where}:{error_type}"
        if now - _last_sent.get(key, -COOLDOWN_S) < COOLDOWN_S:
            _held[key] = _held.get(key, 0) + 1
            return False
        _last_sent[key] = now
        repeats = _held.pop(key, 0)
    more = f" (+{repeats} more since the last alert)" if repeats else ""
    _send(f"FeeLens {kind}: {error_type or 'failed'} at {where}{more}. Details: var/errors.jsonl")
    return True


class ErrorLogHandler(logging.Handler):
    """Turns ERROR log records from any pce module into alerts. Only the logger name is kept, not the text."""

    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)

    def emit(self, rec: logging.LogRecord) -> None:
        if rec.name == __name__:
            return
        err = rec.exc_info[0].__name__ if rec.exc_info and rec.exc_info[0] else ""
        try:
            record("logged error", rec.name, err)
        except Exception:  # logging must never raise
            self.handleError(rec)


def _without_query(rec: logging.LogRecord) -> bool:
    """A search such as ``?q=<client name>`` must not reach the web server's request log."""
    if isinstance(rec.args, tuple) and len(rec.args) == 5:  # uvicorn: client, method, path, version, status
        client, method, path, *rest = rec.args
        rec.args = (client, method, str(path).split("?")[0], *rest)
    return True


def install() -> None:
    logging.getLogger("uvicorn.access").addFilter(_without_query)
    root = logging.getLogger("pce")
    if not any(isinstance(h, ErrorLogHandler) for h in root.handlers):
        root.addHandler(ErrorLogHandler())
