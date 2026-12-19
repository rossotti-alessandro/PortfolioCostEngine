"""Model providers behind one interface, privacy gate and local traces (SC-21.2). No real network call."""

import json
import os
import tempfile

os.environ.setdefault("PCE_DATA_DIR", tempfile.mkdtemp(prefix="pce-test-"))

import httpx
import pytest

from pce import egress
from pce.ai import providers, trace
from pce.db import data_dir


@pytest.fixture
def wire(monkeypatch):
    """Capture requests; answer with the canned body for the provider host."""
    seen: list[httpx.Request] = []
    answers = {
        "127.0.0.1": {
            "choices": [{"message": {"content": "local says hi"}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 3},
        },
        "api.anthropic.com": {
            "model": "claude-fable-5-2",
            "content": [{"type": "text", "text": "claude says hi"}],
            "usage": {"input_tokens": 20, "output_tokens": 4},
        },
        "generativelanguage.googleapis.com": {
            "candidates": [{"content": {"parts": [{"text": "gemini says hi"}]}}],
            "usageMetadata": {"promptTokenCount": 30, "candidatesTokenCount": 5},
        },
    }

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json=answers[req.url.host])

    real = egress.client
    monkeypatch.setattr(egress, "client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-anthropic")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-gemini")
    monkeypatch.setenv("PCE_OPENAI_API_KEY", "test-key-openai")
    (data_dir() / "ai-traces.jsonl").unlink(missing_ok=True)
    return seen


def traces() -> list[dict]:
    return [json.loads(x) for x in (data_dir() / "ai-traces.jsonl").read_text().splitlines()]


def test_openai_compatible_local_server(wire):
    p = providers.get("openai:qwen3-vl-4b@http://127.0.0.1:8091/v1", purpose="client")
    out = p.complete("SYNTHETIC question", images=[b"\x89PNG fake"], system="be brief")
    assert out.text == "local says hi" and (out.tokens_in, out.tokens_out) == (11, 3)
    body = json.loads(wire[0].content)
    assert wire[0].url.path == "/v1/chat/completions" and body["temperature"] == 0
    assert body["messages"][0] == {"role": "system", "content": "be brief"}
    assert body["messages"][1]["content"][0]["image_url"]["url"].startswith("data:image/png;base64,")


def test_anthropic_messages_api_shape(wire):
    p = providers.get("anthropic:claude-fable-5-2", purpose="public-benchmark")
    out = p.complete("SYNTHETIC page", images=[b"png"], system="list fees")
    assert out.text == "claude says hi" and out.tokens_in == 20
    req = wire[0]
    body = json.loads(req.content)
    assert req.url == providers.ANTHROPIC_URL and req.headers["x-api-key"] == "test-key-anthropic"
    assert req.headers["anthropic-version"] == "2023-06-01" and body["system"] == "list fees"
    assert body["messages"][0]["content"][0]["source"]["media_type"] == "image/png"


def test_gemini_generate_content_shape(wire):
    p = providers.get("gemini:gemini-2.5-pro", purpose="public-benchmark")
    out = p.complete("SYNTHETIC page")
    assert out.text == "gemini says hi" and out.tokens_out == 5
    assert wire[0].url.path.endswith("/models/gemini-2.5-pro:generateContent")
    assert wire[0].headers["x-goog-api-key"] == "test-key-gemini"


def test_hosted_provider_refused_for_client_documents_by_default(wire, monkeypatch):
    monkeypatch.delenv("PCE_ALLOW_EXTERNAL_AI", raising=False)
    for spec in (
        "anthropic:claude-opus-5-5",
        "gemini:gemini-2.5-pro",
        "openai:gpt@https://api.example.test/v1",
    ):
        with pytest.raises(providers.ProviderRefused, match="refused"):
            providers.get(spec, purpose="client")
    monkeypatch.setenv("PCE_ALLOW_EXTERNAL_AI", "true")
    monkeypatch.setattr(providers, "masking_available", lambda: False)
    with pytest.raises(providers.ProviderRefused, match="masking"):
        providers.get("anthropic:claude-opus-5-5", purpose="client")
    assert providers.get("openai:qwen@http://192.168.1.20:8080/v1", purpose="client").hosted is False


def test_hosted_client_call_masks_text_and_refuses_images(wire, monkeypatch):
    monkeypatch.setenv("PCE_ALLOW_EXTERNAL_AI", "true")
    monkeypatch.setattr(providers, "masking_available", lambda: True)
    monkeypatch.setattr(providers.pii, "redact", lambda t: t.replace("Mario Rossi", "[NAME]"), raising=False)
    p = providers.get("anthropic:claude-opus-5-5", purpose="client")
    p.complete("Custody fee for SYNTHETIC Mario Rossi?")
    assert "Mario Rossi" not in wire[0].content.decode() and "[NAME]" in wire[0].content.decode()
    with pytest.raises(providers.ProviderRefused, match="images"):
        p.complete("page", images=[b"png"])


def test_missing_key_and_unknown_kind_refused(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(providers.ProviderRefused, match="API key"):
        providers.get("anthropic:claude-fable-5-2", purpose="public-benchmark")
    with pytest.raises(providers.ProviderRefused, match="unknown provider"):
        providers.get("mystery:model", purpose="public-benchmark")


def test_every_call_is_traced_without_text(wire):
    providers.get("anthropic:claude-fable-5-2", purpose="public-benchmark").complete("SECRETWORD SYNTHETIC")
    rec = traces()[-1]
    assert rec["gen_ai.system"] == "anthropic" and rec["gen_ai.usage.input_tokens"] == 20
    assert rec["outcome"] == "ok" and rec["seconds"] >= 0
    assert "SECRETWORD" not in json.dumps(traces())


def test_failed_call_is_traced_with_error_type(monkeypatch):
    def boom(req):
        return httpx.Response(500, json={})

    real = egress.client
    monkeypatch.setattr(egress, "client", lambda **kw: real(transport=httpx.MockTransport(boom), **kw))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    with pytest.raises(httpx.HTTPStatusError):
        providers.get("anthropic:claude-fable-5-2", purpose="public-benchmark").complete("x")
    rec = traces()[-1]
    assert rec["outcome"] == "error" and rec["error"] == "HTTPStatusError"


def test_span_exports_otlp_when_configured(monkeypatch):
    sent: list[dict] = []
    real = egress.client
    handler = lambda req: (sent.append(json.loads(req.content)), httpx.Response(200))[1]  # noqa: E731
    monkeypatch.setattr(egress, "client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    monkeypatch.setenv("PCE_OTLP_ENDPOINT", "https://langfuse.example.test/api/public/otel")
    with trace.span("qa.answer", document_count=3):
        pass
    span = sent[0]["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
    assert (
        span["name"] == "qa.answer"
        and {"key": "document_count", "value": {"stringValue": "3"}} in span["attributes"]
    )
