# ADR 0006 — AI orchestration in plain Python; traces as OpenTelemetry spans kept locally

Status: Accepted, 2026-12-17 (story SC-21.1). Revisit triggers at the end.

## Context

Ale asked on 2026-12-17 for document Q&A (RAG), a router that sends each document or page to the right reader
or model, multi-agent steps, several model providers tested in the model factory, and asked whether to use
LangChain, LangGraph, and Langfuse or LangSmith for traces.

What exists: the extraction pipeline is deterministic Python (finder, type parsers, verify). Two small agent
graphs are hand-written and guarded: `extraction/revalidate.py` (triage, readers, reconcile, critic, decide)
and `extraction/expert.py` (a model answers with a line number and the printed number; the app pins it and a
person confirms). ADR 0004 keeps client content local. Ale, 17 Dec: no hosted model at runtime on client
documents; hosted models (Claude Fable 5.2, Opus 5.5) are used as engineers and in benchmarks on public pages.

## Decision

1. **Orchestration: plain Python, no LangChain, no LangGraph.** New agent steps (router, reader, checker,
   reviewer, Q&A answerer) are typed functions and a small explicit graph like `revalidate.py`. Model access
   goes through one `pce.ai.providers` interface with three adapters (OpenAI-compatible local server for
   llama.cpp/Ollama/vLLM, Anthropic Messages API, Gemini), all built on `pce.egress`.
2. **Traces: OpenTelemetry GenAI-style spans written locally** (`var/ai-traces.jsonl`: step, provider, model,
   tokens, latency, guard outcome, ids; never prompt or document text by default). An optional OTLP export
   (`PCE_OTLP_ENDPOINT`, through `pce.egress`) can feed a **self-hosted Langfuse** on the Swiss host later.
3. **LangSmith: no.** Langfuse SaaS: no for client data (same reason).

## Options considered

| Option | For | Against | Verdict |
|---|---|---|---|
| LangChain | many integrations | wraps calls we make in a few lines; frequent API churn; hides the guards that are the product (pin to printed number, never change a total) | no |
| LangGraph (MIT, `langgraph` + `langchain-core`) | checkpoints, interrupts for human review, streaming | our graphs have 3-5 nodes; human review and persistence already exist (review queue, `upload_job` table); adds a dependency tree to a security-reviewed backend | no now; revisit (below) |
| Plain Python graph | already used and tested; every guard visible in one file; no new dependency | we write the small runner ourselves | **yes** |
| LangSmith | polished UI, evals | self-hosting is an Enterprise add-on on Kubernetes with a licence key; otherwise traces (which would include document text) go to LangChain's cloud, against ADR 0004 | **no** |
| Langfuse self-hosted (core MIT, `/ee` features licensed) | open source, accepts OpenTelemetry traces, evals and prompt versions | needs PostgreSQL, ClickHouse, Redis/Valkey and S3-compatible storage: too heavy for the 1-2 GB pilot machine | later, on the Swiss host, via OTLP |
| Local JSONL spans | zero services, works on the pilot machine, same fields as OTel GenAI | no UI beyond the pipeline view | **yes, now** |

Sources (read 2026-12-17): Langfuse self-hosting components and licence
(<https://langfuse.com/self-hosting>, <https://langfuse.com/open-source>), Langfuse OpenTelemetry ingestion
(<https://langfuse.com/docs/opentelemetry/get-started>), LangSmith self-hosted is an Enterprise add-on on
Kubernetes (<https://docs.langchain.com/langsmith/self-hosted>), LangGraph licence MIT
(<https://pypi.org/project/langgraph/>).

## Consequences

- SC-21.2 builds `pce.ai.providers` + `pce.ai.trace`; SC-21.3 the router and agent roles; SC-16.5 the Q&A.
- Hosted providers refuse client documents unless `PCE_ALLOW_EXTERNAL_AI=true` and masking (SC-11.9) is
  wired in; the model factory may call them on public benchmark pages only.
- Swapping in LangGraph later stays cheap: each node is already a function with typed input and output.

## Revisit when

- An agent graph needs more than about 8 nodes, loops with retries across tools, or pauses mid-graph for a
  person and resumes days later: then LangGraph's checkpointer earns its dependencies.
- FeeLens runs on the Swiss host with several analysts: then stand up self-hosted Langfuse and turn on OTLP.
