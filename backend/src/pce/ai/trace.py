"""One JSON line per model call (ADR 0006): what ran, how long, how many tokens, what the guards said.

Fields follow the OpenTelemetry GenAI conventions (``gen_ai.system``, ``gen_ai.request.model``, token usage)
so the same records can feed a self-hosted Langfuse later. Never prompt text, answers or document content:
only ids, counts, timings and outcomes (ADR 0004 point 5). Written to ``var/ai-traces.jsonl``; with
``PCE_OTLP_ENDPOINT`` set (an OTLP/HTTP JSON receiver, for example self-hosted Langfuse), each span is also
posted there through ``pce.egress``.
"""

from __future__ import annotations

import json
import logging
import os
import secrets
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx

from .. import egress
from ..db import data_dir

log = logging.getLogger(__name__)
_lock = threading.Lock()


def _write(rec: dict[str, Any]) -> None:
    with _lock, (data_dir() / "ai-traces.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    endpoint = os.environ.get("PCE_OTLP_ENDPOINT", "").strip()
    if endpoint.startswith("https://") or endpoint.startswith("http://127.0.0.1"):
        _export(endpoint, rec)


def _export(endpoint: str, rec: dict[str, Any]) -> None:
    attrs = [
        {"key": k, "value": {"stringValue": str(v)}}
        for k, v in rec.items()
        if k not in ("trace_id", "span_id", "start", "end", "name") and v is not None
    ]
    span = {
        "traceId": rec["trace_id"],
        "spanId": rec["span_id"],
        "name": rec["name"],
        "startTimeUnixNano": str(int(rec["start"] * 1e9)),
        "endTimeUnixNano": str(int(rec["end"] * 1e9)),
        "attributes": attrs,
    }
    body = {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "feelens"}, "spans": [span]}]}]}
    host = httpx.URL(endpoint).host
    try:
        with egress.client(extra_hosts=frozenset({host}), timeout=5) as c:
            c.post(endpoint.rstrip("/") + "/v1/traces", json=body)
    except Exception as exc:  # a trace that cannot be exported never breaks the step
        log.warning("trace export failed: %s", type(exc).__name__)


@contextmanager
def span(name: str, trace_id: str | None = None, **attrs: Any) -> Iterator[dict[str, Any]]:
    """Time a step; the caller adds counts and outcomes to the yielded dict. Errors are traced, re-raised."""
    rec: dict[str, Any] = {
        "name": name,
        "trace_id": trace_id or secrets.token_hex(16),
        "span_id": secrets.token_hex(8),
        "start": time.time(),
        **attrs,
    }
    try:
        yield rec
        rec.setdefault("outcome", "ok")
    except Exception as exc:
        rec["outcome"] = "error"
        rec["error"] = type(exc).__name__
        raise
    finally:
        rec["end"] = time.time()
        rec["seconds"] = round(rec["end"] - rec["start"], 3)
        _write(rec)
