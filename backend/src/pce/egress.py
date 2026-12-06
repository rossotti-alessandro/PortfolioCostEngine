"""The one way FeeLens calls out (SC-11.5, ADR 0004): an httpx client that reaches allowlisted hosts only
and refuses a request whose URL or body holds a personal identifier.

Allowed: the public registers and reference rates that receive ISINs, currency codes and dates (ESMA FIRDS,
OpenFIGI, ECB, SNB), plus the expert model's own host when one is set up (the expert module decides whether
a hosted one is allowed at all). A blocked request raises ``EgressBlocked`` before anything is sent; it is an
``httpx.RequestError``, so callers treat it like being offline: the figure stays unknown, never zero.
Logs carry the host and the kinds found, never the payload.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import unquote

import httpx

from .errors import PceError
from .pii import detect

log = logging.getLogger(__name__)

PUBLIC_HOSTS = frozenset(
    {
        "registers.esma.europa.eu",  # FIRDS: ISIN -> instrument type
        "api.openfigi.com",  # ISIN -> instrument type
        "data-api.ecb.europa.eu",  # euro reference FX rates
        "data.snb.ch",  # Swiss money market rates (cash drag)
    }
)
MAX_SCAN_BYTES = 2_000_000  # larger bodies are page images for the expert model, already masked upstream


class EgressBlocked(PceError, httpx.RequestError):
    """An outbound request was stopped: host not allowed, or personal data in it."""


def _guard(allowed: frozenset[str]):
    def check(request: httpx.Request) -> None:
        host = request.url.host
        if host not in allowed:
            log.warning("egress blocked: host %s not allowed", host)
            raise EgressBlocked(f"blocked: {host} is not an allowed destination", request=request)
        text = unquote(str(request.url))
        body = request.content if len(request.content) <= MAX_SCAN_BYTES else b""
        text += "\n" + body.decode("utf-8", "replace")
        kinds = sorted({s.kind for s in detect(text)})
        if kinds:
            log.warning("egress blocked: %s found in a request to %s", ",".join(kinds), host)
            raise EgressBlocked("blocked: would send personal data", request=request)

    return check


def client(*, extra_hosts: frozenset[str] = frozenset(), **kwargs: Any) -> httpx.Client:
    """An httpx client restricted to ``PUBLIC_HOSTS`` (plus ``extra_hosts``) with the payload check."""
    return httpx.Client(event_hooks={"request": [_guard(PUBLIC_HOSTS | extra_hosts)]}, **kwargs)
