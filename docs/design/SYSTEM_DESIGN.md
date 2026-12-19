# FeeLens system design

v2, 2026-12-19 (SC-16.10, replaces v1 of 2026-12-02). Numbers are dated and marked **app** (on `main`) or
**lab**. Details live in: [COST_PROTOCOL](../research/COST_PROTOCOL.md) (method),
[INFRA_AND_MODELS](../research/INFRA_AND_MODELS.md) (servers, models, cost),
[MODEL_FACTORY](../research/MODEL_FACTORY.md) (benchmarks), [SOTA_SCAN](../research/SOTA_SCAN.md) (140 links),
[MAPPING_AUDIT](../research/MAPPING_AUDIT.md), ADRs 0001-0006.

## 1. Problem and principles

A Swiss wealth manager must show a prospect what their bank really costs. Today an analyst spends 5-12 h
per prospect reading statements, cost reports, KIDs and price lists (estimate, value-assessment 2 Dec).
FeeLens reads them, finds every holding and fee with its page and box, computes the all-in annual cost and
compares it with the manager's proposal.

**No source, no verified figure. Missing is never zero. No model writes a number. Client data stays in Switzerland.**

## 2. Requirements

### Functional

| Id | Requirement | Status (app) |
|---|---|---|
| FR-1 | Upload PDF, Excel/CSV, photos, camera scans; many files, drag and drop | done |
| FR-2 | Read digital, scanned, photographed pages in EN/DE/FR/IT | done |
| FR-3 | Extract holdings, totals, fees, rates, KID costs, tariffs, trades, each with page + box | done |
| FR-4 | Flag doubtful values with a reason; never drop or fix silently | done |
| FR-5 | Review: accept / correct / reject / add by hand, history, four-eyes release | done |
| FR-6 | Merge many documents and banks into one book of record, idempotent | done |
| FR-7 | Ten cost layers: proven, estimated, implicit range, unknown list | done |
| FR-8 | Same-holdings and changed-holdings comparison, payback | done |
| FR-9 | Every number opens its trace to the highlighted source line | done |
| FR-10 | Client report PDF EN/IT, no internal margin, no IBAN | done |
| FR-11 | Missing-document letters per bank (FinSA) | done |
| FR-12 | Ask the documents: answers cite printed lines | done (BM25) |
| FR-13 | CRM home, pipeline, firm overview | done |

### Non-functional

| Id | Quality | Target | Now (date, source) |
|---|---|---|---|
| NFR-1 | Fees found, unseen digital layouts | ≥ 98% with person confirming the rest | app 68-83%; + table model 82-89%; lab ensemble of fast readers 85-96% (h5/h5b/h6, 19 Dec) |
| NFR-2 | Sure-but-wrong (accepted, wrong) | ≤ 1% | 26 / 1,206 app, 21 with table model (h5) |
| NFR-3 | Scans / photos | ≥ 95% of digital | RapidOCR 75.6% vs 83.1% digital (h5) |
| NFR-4 | Latency, 40-page pack | ≤ 5 min default path | ~2 min est. from per-page timings |
| NFR-5 | Privacy | no client content leaves; ISIN-only lookups | egress allowlist + PII block (app) |
| NFR-6 | Tenant isolation | no cross-tenant read | tested per query (app) |
| NFR-7 | Audit | every number traceable; sealed log | hash-chained audit (app) |
| NFR-8 | Reproducible | same inputs → same totals | snapshot hash, Decimal only (app) |
| NFR-9 | Security | MFA, roles, rate limits, AV scan, CSP | done (app, PRs #163-#172) |
| NFR-10 | Availability (pilot) | 1 node, daily encrypted backup, restore tested | backups checked + scheduled (app) |
| NFR-11 | Cost | < CHF 5 compute per analysis | ~CHF 2-3 est. (INFRA §4) |

### Agentic requirements

| Id | Rule | Why |
|---|---|---|
| AR-1 | A model may read, rank, propose; never write a value into a total | LLMs compose plausible wrong digits |
| AR-2 | Every proposal must quote a figure printed on the cited line, else discarded | grounding check (expert, Q&A) |
| AR-3 | Agents never drop a figure; doubt goes to review | drop-mode critic lost 175 real fees (lab, Nov) |
| AR-4 | Reviewers must be different methods, not copies | same-model agents share errors (SOTA_SCAN) |
| AR-5 | Bounded: ≤ 4 tool steps, time limits per page/document, rate limit on expert | cost and latency caps |
| AR-6 | Hosted models refused for client data unless org decision + masking | ADR 0004 |
| AR-7 | Every model step traced (JSONL spans, optional self-hosted Langfuse) | ADR 0006 |
| AR-8 | A new method enters the app only if it wins on held-out gold it never saw | model factory gate |

## 3. Architecture

```mermaid
flowchart LR
  U[Analyst<br/>browser / phone] -->|HTTPS| C[Caddy<br/>TLS, reverse proxy]
  C --> API[FastAPI<br/>auth+MFA, roles, CSRF,<br/>rate limits, upload caps]
  API --> AV[ClamAV] 
  API --> Q[job queue<br/>background reading]
  Q --> W[worker pool<br/>spawn, cgroup-aware]
  W --> R[reader<br/>text layer / RapidOCR]
  R --> F[finder ∥ type parsers]
  F --> V[verify<br/>re-read, arithmetic]
  V --> RT{router}
  RT -->|sure| DB
  RT -->|doubt| RV[reviewers, optional<br/>table model · local VLM · expert]
  RV --> DB[(SQLite → PostgreSQL<br/>facts, reviews, audit)]
  API --> AN[analysis<br/>book of record, cascade]
  AN --> FIN[finance engine<br/>Decimal, inclusion graph]
  AN --> REP[report PDF EN/IT]
  API --> QA[Ask the documents<br/>BM25 + cited lines]
  API -. ISIN / ccy+date only .-> EXT[FIRDS, OpenFIGI,<br/>ECB, SNB]
```

**Gateway, limits, balancing.** Caddy terminates TLS and proxies to one FastAPI node. The app enforces rate
limits (per address 600/min, per person 300/min, writes 60/min, uploads 60/h, PDF 30/10 min, expert 20/h),
100 MB request cap, 200 pages / 30 photos per upload, OCR 120 s per page and 900 s per document. No load
balancer at pilot scale: Safe Capital needs tens of analyses per month; one 4-vCPU node reads a 40-page pack
in ~2 min. Scale path: Caddy/Traefik balances N stateless API nodes, PostgreSQL, object storage, a shared
queue and a separate OCR/VLM worker pool (GPU per second if needed).

## 4. User workflow

```mermaid
sequenceDiagram
  autonumber
  actor A as Analyst
  participant F as FeeLens
  participant S as Senior
  A->>F: create prospect, drop documents / take photos
  F-->>A: per-file progress; doc type; what is missing
  F->>F: read → find → verify → route doubts to reviewers
  A->>F: open Costs: proven, estimated, implicit range, gaps
  A->>F: click any number → trace to page box
  A->>F: confirm / correct flagged figures; ask the documents
  A->>F: send missing-document letter to the bank
  S->>F: four-eyes approval (snapshot hash)
  F-->>A: client report EN/IT, comparison with proposal
```

## 5. Extraction pipeline

| # | Stage | Method (app) | Optional / lab |
|---|---|---|---|
| 1 | Intake | MIME sniff, caps, SHA-256 dedupe, ClamAV, photo deskew | – |
| 2 | Read | pdfplumber text layer; RapidOCR (PP-OCR ONNX) for scans; Tesseract fallback | PaddleOCR-VL, granite-docling (to test) |
| 3 | Structure | sections, tables, parent-child rows | Docling TableFormer (`PCE_TABLE_MODEL`), heron layout |
| 4 | Find | geometry finder: row label, column header, section path | learned linker; weighted vote of 6 readers (lab 86.6-94.9%, PR #179) |
| 5 | Parse | type parsers: statement, ex-post, KID, tariff, trades, SP, eCH-0196 | – |
| 6 | Verify | second reading of value crop, sums vs printed totals | Jev misread ranker |
| 7 | Route | review if scanned, OCR conf < 0.85, many doubts, unknown type, cost report/tariff | – |
| 8 | Review | analyst; expert agent on demand (local LLM, guarded) | Qwen3-VL headings (`PCE_VLM_CONTEXT`); hosted reviewer lab only |
| 9 | Cascade | ten layers, best source per cost: observed > contractual > public tariff > estimated | – |

Fee-type naming is the weakest step today (24% of typed labels right, MAPPING_AUDIT); SC-5.49 fixes it.

## 6. RAG and multi-agent

- **No retrieval in the number path.** A pack is 10-200 pages; reading every page costs ~1 s/page digital.
  Retrieval would only risk missing a fee.
- **RAG where it helps: questions.** "Ask the documents": BM25 over every line with ±window context, a
  fee-type term on figure lines; the optional local writer must quote figures printed on the cited lines.
  Next (factory permutation): hybrid BM25 + local embeddings + cross-encoder rerank (literature: recall@5
  0.64 → 0.82); section locator for 100+ page prospectuses (SC-16.9).
- **Multi-agent = fixed DAG, diverse reviewers.** Reader → finder ∥ parser → verifier → router → reviewers.
  Two different readers that must agree removed confident errors (arena: 0% wrong accepted); the router
  with a reviewer took found 57.5 → 74.9% and wrong accepted 27 → 0 (lab, 37 pages). No LangChain/LangGraph:
  plain Python, traced (ADR 0006).

## 7. Benchmark framework

`scripts/bench-pipeline.sh` (tiers quick … all) and `pce.evaluation.factory` permute reader × structure ×
linker × reviewer × router on: ocrbench (regression floor), held-out gold (77 pages), fresh run-once sets
h2-h5 (never seen by engineers), KID gold, realistic synthetic statements under 7 picture conditions,
FinTabNet/CORD. Metrics: found, sure-but-wrong, review load, s/page, 95% CI. Owned by the thread
"Expand real-document tests and benchmarks" (SC-17.22: 20 methods).

## 8. Why FeeLens, not a generic pipeline

| Option | What it gives | What it lacks for this job |
|---|---|---|
| Google Document AI / Azure DI / Textract | OCR, forms, tables | fee taxonomy, cost cascade, Swiss tariffs, evidence-to-total trace; data in their cloud |
| Claude / Gemini reading PDFs | best raw reading: Fable 98.4% on public pages (lab) | client data leaves CH; no Decimal engine (LLM arithmetic); ~USD 5 per pack; not reproducible |
| Cursor / Claude Code | a coding tool, not a pipeline | – |
| **FeeLens** | evidence per figure, deterministic costs, local, ~CHF 2 per pack | local reading 79-83% today, 85-96% with the lab ensemble (needs Ale's OK); closing the gap with Claude as engineer, not runtime reader |

FeeLens can add a hosted reviewer later (app + Fable 98.9%, lab) if Safe Capital decides it, without
changing the engine. No public Swiss/EU tool was found that extracts fees with page evidence (SOTA_SCAN;
absence of evidence, not proof).

## 9. Deployment and cost

| Stage | Where | Cost |
|---|---|---|
| Demo | Render free (old branch) / Oracle Always Free Zurich | 0 |
| Pilot | Swiss VM 4 vCPU / 16 GB (Infomaniak) or Safe Capital machine, encrypted disk, backups | ~CHF 45/mo from 2027 |
| Production | Swiss VM 8 vCPU / 32 GB + PostgreSQL; GPU per second (Exoscale) only if a VLM wins | ~CHF 100/mo + bursts |

## 10. Open gaps

SC-5.49 fee-type mapping · document type 10/23 on h5 · scans 8 pts below digital · PostgreSQL untested ·
Render on old branch · pilot on real Swiss statements (biggest risk) · privacy decision for any hosted model.
