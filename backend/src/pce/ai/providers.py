"""Language and vision models behind one interface (ADR 0006, SC-21.2).

    provider = providers.get("openai:qwen3-vl-4b@http://127.0.0.1:8091/v1", purpose="client")
    out = provider.complete("Which line names the custody fee?", images=[png])

Spec strings: ``openai:<model>@<base url>`` (any OpenAI-compatible server: llama.cpp, Ollama, vLLM),
``anthropic:<model>`` (Claude, e.g. ``claude-opus-5-5``, ``claude-sonnet-5-5``; key ``ANTHROPIC_API_KEY``),
``gemini:<model>`` (key ``GEMINI_API_KEY``). Every request goes through ``pce.egress``: the provider's host
is the only extra destination and the PII block scans every body.

Privacy gate (ADR 0004; Ale, 17 Dec 2026: no hosted model at runtime on client documents): purpose
``client`` refuses a hosted provider unless ``PCE_ALLOW_EXTERNAL_AI=true`` and name masking (SC-11.9) is
available. Purpose ``public-benchmark`` is for the model factory on public gold pages only. A local server
(loopback or private address) is always allowed. Each call is traced (``pce.ai.trace``), without text.
"""

from __future__ import annotations

import base64
import ipaddress
import os
import time
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import urlparse

import httpx

from .. import egress, pii
from ..errors import PceError
from . import trace

Purpose = Literal["client", "public-benchmark"]
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class ProviderRefused(PceError):
    """Privacy rules forbid this provider for this purpose, or it is not set up."""


@dataclass
class Completion:
    text: str
    model: str
    tokens_in: int | None = None
    tokens_out: int | None = None
    seconds: float = 0.0


@dataclass
class Provider:
    kind: Literal["openai", "anthropic", "gemini"]
    model: str
    base_url: str = ""
    api_key: str = field(default="", repr=False)
    timeout: float = 300.0
    mask: bool = False  # hosted provider on client text: every prompt goes through pii.redact first

    @property
    def name(self) -> str:
        return f"{self.kind}:{self.model}"

    @property
    def hosted(self) -> bool:
        return self.kind != "openai" or not is_local(self.base_url)

    def _host(self) -> str:
        url = (
            self.base_url
            if self.kind == "openai"
            else ANTHROPIC_URL
            if self.kind == "anthropic"
            else GEMINI_URL
        )
        return httpx.URL(url.format(model=self.model)).host

    def complete(
        self,
        prompt: str,
        images: list[bytes] = (),
        system: str = "",
        max_tokens: int = 1024,
        step: str = "llm",
    ) -> Completion:
        """One user turn (text plus optional PNG images) -> the model's text. Temperature 0, except on Claude:
        current models answer 400 to any sampling parameter."""
        if self.mask:
            if images:
                raise ProviderRefused(
                    f"{self.name}: page images cannot be masked; not sent to a hosted model"
                )
            try:
                prompt, system = pii.redact(prompt), pii.redact(system) if system else system
            except pii.LeakError as exc:
                raise ProviderRefused(f"{self.name}: masking left an identifier; nothing was sent") from exc
        with trace.span(step, **{"gen_ai.system": self.kind, "gen_ai.request.model": self.model}) as sp:
            t0 = time.perf_counter()
            with egress.client(extra_hosts=frozenset({self._host()}), timeout=self.timeout) as http:
                out = getattr(self, f"_{self.kind}")(http, prompt, list(images), system, max_tokens)
            out.seconds = round(time.perf_counter() - t0, 3)
            sp["gen_ai.usage.input_tokens"], sp["gen_ai.usage.output_tokens"] = out.tokens_in, out.tokens_out
            return out

    def _openai(
        self, http: httpx.Client, prompt: str, images: list[bytes], system: str, n: int
    ) -> Completion:
        content: list[dict] = [
            {"type": "image_url", "image_url": {"url": "data:image/png;base64," + _b64(img)}}
            for img in images
        ]
        content.append({"type": "text", "text": prompt})
        msgs = ([{"role": "system", "content": system}] if system else []) + [
            {"role": "user", "content": content}
        ]
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        body = {"model": self.model, "temperature": 0, "max_tokens": n, "messages": msgs}
        r = http.post(f"{self.base_url.rstrip('/')}/chat/completions", json=body, headers=headers)
        r.raise_for_status()
        d = r.json()
        u = d.get("usage") or {}
        return Completion(
            d["choices"][0]["message"]["content"] or "",
            self.model,
            u.get("prompt_tokens"),
            u.get("completion_tokens"),
        )

    def _anthropic(
        self, http: httpx.Client, prompt: str, images: list[bytes], system: str, n: int
    ) -> Completion:
        content: list[dict] = [
            {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _b64(img)}}
            for img in images
        ]
        content.append({"type": "text", "text": prompt})
        body: dict = {
            "model": self.model,
            "max_tokens": n,
            "messages": [{"role": "user", "content": content}],
        }
        if system:
            body["system"] = system
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01"}
        r = http.post(ANTHROPIC_URL, json=body, headers=headers)
        r.raise_for_status()
        d = r.json()
        text = "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
        u = d.get("usage") or {}
        return Completion(text, d.get("model", self.model), u.get("input_tokens"), u.get("output_tokens"))

    def _gemini(
        self, http: httpx.Client, prompt: str, images: list[bytes], system: str, n: int
    ) -> Completion:
        parts: list[dict] = [{"inline_data": {"mime_type": "image/png", "data": _b64(img)}} for img in images]
        parts.append({"text": prompt})
        body: dict = {
            "contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": n},
        }
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        r = http.post(
            GEMINI_URL.format(model=self.model), json=body, headers={"x-goog-api-key": self.api_key}
        )
        r.raise_for_status()
        d = r.json()
        cands = d.get("candidates") or [{}]
        text = "".join(p.get("text", "") for p in cands[0].get("content", {}).get("parts", []))
        u = d.get("usageMetadata") or {}
        return Completion(text, self.model, u.get("promptTokenCount"), u.get("candidatesTokenCount"))


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def is_local(url: str) -> bool:
    """Loopback, private-network or .local host: the data stays on the firm's machines."""
    host = urlparse(url).hostname or ""
    if host == "localhost" or host.endswith(".local"):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private


def masking_available() -> bool:
    names = getattr(pii, "names_available", None)
    return bool(getattr(pii, "redact", None) and names and names())


def parse(spec: str) -> Provider:
    kind, _, rest = spec.partition(":")
    if kind == "openai":
        model, _, url = rest.partition("@")
        if not url:
            raise ProviderRefused("openai providers need a base url: openai:<model>@http://127.0.0.1:8091/v1")
        return Provider("openai", model, url, os.environ.get("PCE_OPENAI_API_KEY", ""))
    if kind == "anthropic":
        return Provider("anthropic", rest, api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
    if kind == "gemini":
        return Provider("gemini", rest, api_key=os.environ.get("GEMINI_API_KEY", ""))
    raise ProviderRefused(f"unknown provider kind {kind!r} (openai, anthropic, gemini)")


def get(spec: str, purpose: Purpose) -> Provider:
    """A provider for ``spec``, or ``ProviderRefused`` when privacy rules or missing keys forbid it."""
    p = parse(spec)
    if not p.model:
        raise ProviderRefused("no model named")
    if p.hosted and not p.api_key:
        raise ProviderRefused(f"{p.name}: no API key in the environment")
    if p.hosted and purpose == "client":
        if os.environ.get("PCE_ALLOW_EXTERNAL_AI", "false").lower() != "true":
            raise ProviderRefused(f"{p.name}: hosted model refused for client documents (ADR 0004)")
        if not masking_available():
            raise ProviderRefused(f"{p.name}: hosted model refused, name masking (SC-11.9) is not available")
        p.mask = True
    return p
