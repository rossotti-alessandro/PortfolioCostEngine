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
import time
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


_unreachable_until: dict[str, float] = {}  # public host -> when it may be asked again
RETRY_AFTER_S = 300.0


class _Client(httpx.Client):
    """Behind a firewall every lookup would wait for its timeout, on every screen. After one failed connection
    a public host is left alone for a few minutes: callers go on as offline at once."""

    def send(self, request: httpx.Request, **kwargs: Any) -> httpx.Response:
        host = request.url.host
        if _unreachable_until.get(host, 0.0) > time.monotonic():
            raise httpx.ConnectError(f"{host} did not answer a moment ago", request=request)
        try:
            return super().send(request, **kwargs)
        except EgressBlocked:
            raise
        except httpx.TransportError:
            if host in PUBLIC_HOSTS:
                _unreachable_until[host] = time.monotonic() + RETRY_AFTER_S
            raise


def client(*, extra_hosts: frozenset[str] = frozenset(), **kwargs: Any) -> httpx.Client:
    """An httpx client restricted to ``PUBLIC_HOSTS`` (plus ``extra_hosts``) with the payload check."""
    return _Client(event_hooks={"request": [_guard(PUBLIC_HOSTS | extra_hosts)]}, **kwargs)
