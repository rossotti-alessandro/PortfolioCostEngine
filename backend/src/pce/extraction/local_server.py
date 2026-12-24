"""The one way to call a local model server (llama.cpp ``llama-server``): loopback addresses only.

A page of a client document may be in the request, so an address that is not this machine is refused and
no proxy is ever used.
"""

from __future__ import annotations

import base64
import json
import urllib.request
from urllib.parse import urlparse

LOOPBACK = {"127.0.0.1", "localhost", "::1"}


class NotLoopback(ValueError):
    """The model server must run on this machine."""


def check_url(url: str) -> str:
    u = urlparse(url)
    host = u.hostname or ""
    if u.scheme != "http" or host not in LOOPBACK:
        raise NotLoopback(f"local model server must be on a loopback address, not {host!r}")
    return url.rstrip("/")


def chat(url: str, content: str | list[dict], **options: object) -> dict:
    """One user turn at temperature 0 -> the server's answer; ``options`` go into the request body."""
    body = {"messages": [{"role": "user", "content": content}], "temperature": 0, **options}
    req = urllib.request.Request(  # noqa: S310 - http to a loopback host, checked by check_url
        f"{check_url(url)}/v1/chat/completions",
        json.dumps(body).encode(),
        {"Content-Type": "application/json"},
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # never through a proxy
    with opener.open(req, timeout=3600) as r:
        return json.load(r)


def picture(png: bytes, prompt: str) -> list[dict]:
    """A page image and a question about it, as message content."""
    url = "data:image/png;base64," + base64.b64encode(png).decode()
    return [{"type": "image_url", "image_url": {"url": url}}, {"type": "text", "text": prompt}]
