# FeeLens system design

v2.1, 2026-12-24 (SC-16.10), main 88c592b. Numbers are dated and marked **app** (on `main`) or
**lab**. Details live in: [COST_PROTOCOL](../research/COST_PROTOCOL.md) (method),
[INFRA_AND_MODELS](../research/INFRA_AND_MODELS.md) (servers, models),
[MODEL_FACTORY](../research/MODEL_FACTORY.md) (benchmarks), [SOTA_SCAN](../research/SOTA_SCAN.md) (140 links),
[MAPPING_AUDIT](../research/MAPPING_AUDIT.md), ADRs 0001-0006.

## 1. Problem and principles

A Swiss wealth manager must show a prospect what their bank really costs. Today an analyst spends 5-12 h
per prospect reading statements, cost reports, KIDs and price lists (estimate, value-assessment 2 Dec).
FeeLens reads them, finds holdings and fees with their page and box, computes the all-in annual cost and
compares it with the manager's proposal.

**No source, no verified figure. Missing is never zero. No model writes a number. Client data stays in Switzerland.**

## 2. Requirements

### Functional

| Id | Requirement | Status (app) |
|---|---|---|
| FR-1 | Upload PDF, Excel/CSV, photos, camera scans; many files, drag and drop | done |
| FR-2 | Read digital, scanned, photographed pages in EN/DE/FR/IT; first support for ES/PT/CA/NL/PL/CS/SV/DA | done |
| FR-3 | Extract holdings, totals, fees, rates, KID costs, tariffs, trades, each with page + box | partly: **holdings only from statement layouts the parser was built for** (NFR-1b) |
| FR-4 | Flag doubtful values with a reason; short list of only the figures a person must accept, by area | done (`check_plan.py`) |
| FR-5 | Review: accept / correct / reject / add by hand, history, four-eyes release | done |
| FR-6 | Merge many documents and banks into one book of record, idempotent | done |
| FR-7 | Ten cost layers: proven, estimated, implicit range, unknown list | done |
| FR-8 | Same-holdings and changed-holdings comparison, payback | done |
| FR-9 | Every number opens its trace to the highlighted source line | done |
| FR-10 | Client report PDF EN/IT, no internal margin, no IBAN | done |
| FR-11 | Missing-document letters per bank (FinSA) | done |
| FR-12 | Ask the documents: answers cite printed lines | partly: words + meaning, local; right line among five shown 46% (was 4%), 85 held-out questions (SC-21.4) |
| FR-13 | CRM home, pipeline, firm overview | done |
| FR-14 | Delete one document or a client, export all data held on a client | done (senior only) |

### Non-functional

| Id | Quality | Target | Now (date, source) |
|---|---|---|---|
| NFR-1 | Fees found, unseen digital pages | ≥ 98%, a person confirms the rest | **88.7%** (2,748/3,099) over seven new sets, each run once on the version of the day: h11 90.5, h12 78.2, h13 97.9, h14 94.5, h15 95.1, h16 78.7 (42 of its fees sit in pictures), h17 82.2 (24 Dec) |
| NFR-1b | Holdings found, real public statements | ≥ 98% | **12.6%** (21/167, 18 documents, mostly North American), date right 2/27 pages ([GOLD_SET](../research/GOLD_SET.md) §7, 24 Dec). The 100% of SC-9.8 is on SYNTHETIC statements in known layouts: never quote it for a new bank |
| NFR-2 | Marked sure but wrong value | ≤ 1% | 15 / 2,817 (h11-h15) |
| NFR-2a | Accepted figures that really are a fee | ≥ 97% | ~9 in 10 on price lists and fee texts; **about half on sets that are mostly client statements** (h15 + h16: 254/504 with PR #207, now on main) |
| NFR-2b | Figures scored ≥ 0.9 that are right | ≥ 97% | h14: price lists and cost illustrations 98.8%; **client statements and reports 61% (h15 + h16), so check all of those** |
| NFR-3 | Scans / photos | ≥ 95% of digital | held-out 37 pages: digital 84.2, scan 81.7, photo 77.5, dark photo 63.3, fax 60.5 (19 Dec, table model off) |
| NFR-4 | Reading time, 40-page pack | ≤ 5 min | 63-81 s for 46 pages in 16 files, 4 cores, table model off (24 Dec); ~3x longer with it on 2 cores |
| NFR-4b | Screen response, 5 people at once | p95 ≤ 1 s | costs screen 0.8 s on SQLite, 0.4 s on PostgreSQL (no pause between clicks, one client). Client list with 50 clients 0.01 s since SC-11.32, 3.0 s on the first call after a restart |
| NFR-5 | Privacy | no client content leaves; ISIN-only lookups | egress allowlist + block on IBAN, AHV, card, account, phone, email (app). Hosted models off; names and addresses are masked before any such call, 88% on 400 unseen outside documents ([GUARDRAILS](../research/GUARDRAILS.md)) |
| NFR-6 | Tenant isolation | no cross-tenant read | tested per query (app) |
| NFR-7 | Audit | every number traceable; sealed log | hash-chained audit (app) |
| NFR-8 | Reproducible | same inputs → same totals | snapshot hash, Decimal only (app) |
| NFR-9 | Security | MFA, roles, rate limits, AV scan, CSP | done (app, PRs #163-#172) |
| NFR-10 | Availability (pilot) | 1 node, daily encrypted backup, restore tested | backups checked + scheduled (app) |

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

### In progress (24 Dec, not on `main`)

Configurable single/multi-agent pipeline and its benchmark · holdings reader for unknown statement layouts. Move a line up only when its PR is merged and measured.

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
  RT -->|doubt| RV[reviewers, optional<br/>local VLM · expert]
  RV --> DB[(SQLite → PostgreSQL<br/>facts, reviews, audit)]
  API --> AN[analysis<br/>book of record, cascade]
  AN --> FIN[finance engine<br/>Decimal, inclusion graph]
  AN --> REP[report PDF EN/IT]
  API --> QA[Ask the documents<br/>words + meaning, reranked<br/>cited lines]
  API -. ISIN / ccy+date only .-> EXT[FIRDS, OpenFIGI,<br/>ECB, SNB]
```

**Gateway, limits, balancing.** Caddy terminates TLS and proxies to one FastAPI node. The app enforces rate
limits (per address 600/min, per person 300/min, writes 60/min, uploads 60/h, PDF 30/10 min, expert 20/h),
100 MB request cap, 200 pages / 30 photos per upload, OCR 120 s per page and 900 s per document. **No load
balancer and no separate API gateway for now**: one firm, tens of analyses per month (assumption), one node;
Caddy plus the app's own limits do both jobs. The rate counters live in the process, so a second node needs a
shared store first. Scale path: Caddy/Traefik balances N stateless API nodes, PostgreSQL, object storage, a shared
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
| 3 | Structure | sections, tables from drawn borders (`ruled.py`), parent-child rows; table model TableFormer (auto: weights + ≥ 4 GB) | heron layout |
| 4 | Find | geometry finder: row label, column header, section path; learned linker adds figures for review only | 684 voting combinations: none beats the app (h7, PR #184) |
| 5 | Parse | type parsers: statement, ex-post, KID, tariff, trades, SP, eCH-0196 | – |
| 6 | Verify | second reading of value crop, sums vs printed totals, `p_right` per figure (`trust.py`), optional local "is this a fee?" check (`fee_check.py`) | Jev misread ranker |
| 7 | Route | review if scanned, OCR conf < 0.85, many doubts, unknown type, cost report/tariff | – |
| 8 | Review | analyst; expert agent on demand (local LLM, guarded) | Qwen3-VL headings (`PCE_VLM_CONTEXT`); hosted reviewer lab only |
| 9 | Cascade | ten layers, best source per cost: observed > contractual > public tariff > estimated | – |

Fee-type naming is the weakest step today (24% of typed labels right, MAPPING_AUDIT); SC-5.49 fixes it.

## 6. RAG and multi-agent

- **No retrieval in the number path.** A pack is 10-200 pages; reading every page costs ~1 s/page digital.
  Retrieval would only risk missing a fee.
- **RAG where it helps: questions.** "Ask the documents": BM25 plus local embeddings (multilingual-e5-small),
  a local reranker and a refusal limit; words only under 2 GB of memory ([QA_SEARCH](../research/QA_SEARCH.md)); the optional local writer must quote figures printed on the cited lines.
  Measured: exact line in the five shown 46%, wrong "not in the documents" 19%. Next: section locator for 100+ page prospectuses (SC-16.9).
- **Multi-agent = fixed DAG, diverse reviewers.** Reader → finder ∥ parser → verifier → router → reviewers.
  Two different readers that must agree removed confident errors (arena: 0% wrong accepted); the router
  with a reviewer took found 57.5 → 74.9% and wrong accepted 27 → 0 (lab, 37 pages). No LangChain/LangGraph:
  plain Python, traced (ADR 0006).

## 7. Benchmark framework (model factory)

One config (`data/bench/factory.toml`) and one command (`scripts/bench-pipeline.sh`) permute reader × table
step × method × combiner × set and write a leaderboard: 32 methods, 684 combinations run so far. Metrics:
found, sure-but-wrong, review load, s/page, 95% CI. A method enters the app only if it wins on pages it never saw.

Gold: 770 different public pages with 19,007 labelled fee figures (`data/gold`, 24 Dec), plus KID gold,
realistic SYNTHETIC statements under 7 picture conditions, FinTabNet/CORD. A set is fresh once, then joins
tuning. Labels were drafted by Claude; the 10% human spot check is still open.

## 8. Why FeeLens, not a generic pipeline

| Option | What it gives | What it lacks for this job |
|---|---|---|
| Google Document AI / Azure DI / Textract | OCR, forms, tables | fee taxonomy, cost cascade, Swiss tariffs, evidence-to-total trace; data in their cloud |
| Claude / Gemini reading PDFs | best raw reading: 92-98% on 37 public pages (lab, 17 Dec) | client data leaves CH; no Decimal engine (LLM arithmetic); not reproducible |
| Cursor / Claude Code | a coding tool, not a pipeline | – |
| **FeeLens** | evidence per figure, deterministic costs, local | local reading 88.7% over seven new sets; every fee it misses needs a person |

A hosted reviewer can be added later, if Safe Capital decides it and masking is in place, without changing
the engine. No public Swiss/EU tool was found that extracts fees with page evidence (SOTA_SCAN;
absence of evidence, not proof).

## 9. Deployment

| Stage | Where |
|---|---|
| Demo | Oracle Always Free Zurich (`deployment/demo-server`) |
| Pilot | Safe Capital machine or Swiss VM, 4 vCPU / 16 GB, encrypted disk, backups |
| Production | Swiss VM, 8 vCPU / 32 GB, PostgreSQL; GPU only if a vision model wins the benchmark |

## 10. Open gaps

SC-5.49 fee-type mapping (223/1,270 labels typed, unchanged on 24 Dec) · **holdings on statements of a new bank (12.6% found)** · fees on client statements (`p_right` unproven) ·
fax and dark photos · 10% gold spot check · PostgreSQL not in the gate ·
Render on old branch · pilot on real Swiss statements (biggest risk) · privacy decision for any hosted model.

## 11. Critical review, 24 Dec

| Question | Verdict | Evidence, next step |
|---|---|---|
| Right shape? | yes | one node, fixed chain, no model in the number path; more services would add failure points, not accuracy |
| Benchmark sound? | mostly | sets new to the app, read once, 95% intervals, 684 combinations. Weak: labels drafted by a model, 10% human check open; no real client documents |
| Accuracy enough? | not for unattended use | **holdings on real public statements 12.6%, the first thing to fix**; fees found 78-98% per set (same 265 unseen pages: 58.1% with the reader of 16 Dec, 90.6% with the version of the day); about half of accepted figures on statements are no fee. A person checks every figure |
| Efficient reading? | yes | NFR-4 |
| Efficient screens? | mostly | the client list recomputed every client on each call (3.0 s at 50); summaries are kept since SC-11.32. One client's costs with 5+ users: NFR-4b |
| Ready for several firms? | no | rate counters and the reading pool live in one process |
| PostgreSQL? | works | full run on PostgreSQL 16: upload, reading, analysis, 0 errors, about 2.5x the throughput of SQLite at 5+ users. Needs the driver as a dependency and a gate run before production |
