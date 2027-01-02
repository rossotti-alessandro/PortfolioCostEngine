# FeeLens system design

v3, 2026-12-25 (SC-16.12), main 399a7793. Accuracy numbers are not repeated here: they live in
[ACCURACY](../ACCURACY.md), from `data/facts.json`. Details live in: [COST_PROTOCOL](../research/COST_PROTOCOL.md) (method),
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
| FR-3 | Extract holdings, totals, fees, rates, KID costs, tariffs, trades, each with page + box | partly: a new layout is read when its column titles or arithmetic are clear, a currency only when the page proves it; the rest is a gap a person fills |
| FR-4 | Flag doubtful values with a reason; short list of only the figures a person must accept, by area | done (`check_plan.py`) |
| FR-5 | Review: accept / correct / reject / add by hand, history; a senior approves score and report or sends them back with a reason | done |
| FR-6 | Merge many documents and banks into one book of record, idempotent | done |
| FR-7 | Ten cost layers: proven, estimated, implicit range, unknown list | done |
| FR-8 | Same-holdings and changed-holdings comparison, payback | done |
| FR-9 | Every number opens its trace to the highlighted source line | done |
| FR-10 | Client report PDF EN/IT, no internal margin, no IBAN | done |
| FR-11 | Missing-document letters per bank (FinSA) | done |
| FR-12 | Ask the documents: answers cite printed lines | partly: words + meaning, local; the right line is among five shown about half the time |
| FR-13 | CRM home, pipeline, firm overview | done |
| FR-14 | Delete one document or a client, export all data held on a client | done (senior only) |
| FR-15 | Limit people to their own clients | done (firm setting, off by default) |

### Non-functional

| Id | Quality | Target | Now (date, source) |
|---|---|---|---|
| NFR-1 | Fees found, unseen digital pages | ≥ 98%, a person confirms the rest | not met, see [ACCURACY](../ACCURACY.md) |
| NFR-1b | Holdings found, real client reports | ≥ 98% | not met, **the weakest point**. SYNTHETIC results are never quoted for a new bank |
| NFR-2 | Marked sure but wrong value | ≤ 1% | 15 / 2,817 (h11-h15, 24 Dec) |
| NFR-2a | Accepted figures that really are a fee | ≥ 97% | not met on client statements: about half. A person checks each one |
| NFR-3 | Scans / photos | ≥ 95% of digital | scans met, photos and fax not met (19 Dec) |
| NFR-4 | Reading time, 40-page pack | ≤ 5 min | 92 s for 46 pages in 16 files, 4 cores, table model on; 67 s with it off (2 Jan 2027, was 205 s and 75 s) |
| NFR-4b | Screen response, 5 people at once | p95 ≤ 1 s | costs screen 0.8 s on SQLite, 0.4 s on PostgreSQL (no pause between clicks, one client). Client list with 300 clients 0.01 s, about 5 s on the first call after a restart |
| NFR-5 | Privacy | no client content leaves; ISIN-only lookups | egress allowlist + block on IBAN, AHV, card, account, phone, email (app). Hosted models off; names and addresses are masked before any such call, 88% on 400 unseen outside documents ([GUARDRAILS](../research/GUARDRAILS.md)) |
| NFR-6 | Tenant isolation | no cross-tenant read | tested per query (app) |
| NFR-7 | Audit | every number traceable; who did what | source box per figure, history per change, one HMAC seal per log entry (§5) |
| NFR-8 | Reproducible | same inputs → same totals | snapshot hash, Decimal only (app) |
| NFR-9 | Security | MFA, roles, rate limits, AV scan, CSP | done (app, PRs #163-#172) |
| NFR-10 | Availability (pilot) | 1 node, daily encrypted backup, restore tested | backup, restore and undo of a failed update drilled on SYNTHETIC data, SQLite and PostgreSQL (24-25 Dec) |
| NFR-11 | Observable | an error is known before a user reports it | §9 |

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
  RT -->|doubt| RV[reviewers, optional<br/>local VLM · expert]
  RV --> DB[(SQLite or PostgreSQL<br/>facts, reviews, audit)]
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
  F-->>A: per-file progress, doc type, what is missing
  F->>F: read → find → verify → route doubts to reviewers
  A->>F: open Costs: proven, estimated, implicit range, gaps
  A->>F: click any number → trace to page box
  A->>F: confirm / correct flagged figures, ask the documents
  A->>F: send missing-document letter to the bank
  alt figures are fine
    S->>F: approve (snapshot hash)
  else something is wrong
    S-->>A: send back with a reason
  end
  F-->>A: client report EN/IT, comparison with proposal
```

## 5. Data, history and access

```mermaid
erDiagram
  PROSPECT ||--o{ DOCUMENT : has
  DOCUMENT ||--o{ FACT : "read into"
  FACT ||--o{ REVIEW : "each change"
  PROSPECT ||--o{ PROPOSAL_VERSION : "each version"
  PROSPECT ||--o{ APPROVAL : "each decision"
  PROSPECT ||--o{ CLIENT_ACCESS : "assigned people"
  PROSPECT ||--o{ AUDIT_EVENT : logs
  AUDIT_EVENT ||--|| AUDIT_SEAL : "sealed by"
  FACT {
    text value_extracted "as read"
    text value_current "as used"
    json evidence "page and box"
  }
  REVIEW {
    text old_value
    text new_value
    text reason
    text user
    text at
  }
  APPROVAL {
    text decision "approved or sent back"
    text snapshot_hash
    int score
  }
```

| What changes | What is kept |
|---|---|
| a figure | the value as read, the value in use, and per change: old, new, reason, person, time |
| the proposal | every version with its author |
| the score or report | each approval or return, with score, verdict, known cost and a fingerprint of the inputs; a later change ends the approval |
| firm settings, people, access | the change in the activity log |
| anything opened, downloaded, exported or deleted | an entry in the activity log. An edited, inserted or missing entry shows in the check |

The schema changes only through numbered Alembic migrations. Money is stored as text and calculated as `Decimal`.
**SQLite** is the default for one firm on one machine; **PostgreSQL 16** is a tested option (CI runs the tests on
both, `pce.copy_database` moves the data and compares every row). How: [OPERATIONS](../app/OPERATIONS.md).

Five roles, checked on the server for every request: analyst, senior, relationship manager, viewer, admin. The admin
manages people and sees no client. With "Assigned clients only" an analyst or relationship manager gets 404 for
any other client. Table: [SECURITY](../app/SECURITY.md).

## 6. Extraction pipeline

| # | Stage | Method (app) | Optional / lab |
|---|---|---|---|
| 1 | Intake | MIME sniff, caps, SHA-256 dedupe, ClamAV, photo deskew | – |
| 2 | Read | pdfplumber text layer; RapidOCR (PP-OCR ONNX) for scans; Tesseract fallback | PaddleOCR-VL, granite-docling (to test) |
| 3 | Structure | sections, tables from drawn borders (`ruled.py`), parent-child rows; table model TableFormer (auto: weights + ≥ 4 GB) | heron layout |
| 4 | Find | geometry finder: row label, column header, section path; learned linker adds figures for review only | 684 voting combinations: none beats the app (h7, PR #184) |
| 5 | Parse | type parsers: statement, ex-post, KID, tariff, trades, SP, eCH-0196. Holdings (`holdings.py`): columns by title or by arithmetic (quantity × price = value), decimal mark and currency proven by the page | – |
| 6 | Verify | second reading of value crop, sums vs printed totals, `p_right` per figure (`trust.py`) | Jev misread ranker |
| 7 | Route | review if scanned, OCR conf < 0.85, many doubts, unknown type, cost report/tariff | – |
| 8 | Review | analyst; expert agent on demand (local LLM, guarded) | Qwen3-VL headings (`PCE_VLM_CONTEXT`); hosted reviewer lab only |
| 9 | Cascade | ten layers, best source per cost: observed > contractual > public tariff > estimated | – |

Fee-type naming is the weakest step today (24% of typed labels right, MAPPING_AUDIT); SC-5.49 fixes it.

## 7. RAG and multi-agent

- **No retrieval in the number path.** A pack is 10-200 pages; reading every page costs ~1 s/page digital.
  Retrieval would only risk missing a fee.
- **RAG where it helps: questions.** "Ask the documents": BM25 plus local embeddings (multilingual-e5-small),
  a local reranker and a refusal limit; words only under 2 GB of memory ([QA_SEARCH](../research/QA_SEARCH.md)); the optional local writer must quote figures printed on the cited lines.
  Next: section locator for 100+ page prospectuses (SC-16.9).
- **Multi-agent = fixed DAG, diverse reviewers.** Reader → finder ∥ parser → verifier → router → reviewers.
  Agent teams are chosen in a config and measured (`data/bench/agents.toml`). An AI fee checker was tried and left
  out: it stopped more good figures than wrong ones ([MODEL_FACTORY](../research/MODEL_FACTORY.md) §10.6). No
  LangChain: plain Python, traced (ADR 0006).

## 8. Benchmark framework (model factory)

One config (`data/bench/factory.toml`) and one command (`scripts/bench-pipeline.sh`) permute reader × table
step × method × combiner × set and write a leaderboard: 32 methods, 684 combinations run so far. Metrics:
found, sure-but-wrong, review load, s/page, 95% CI. A method enters the app only if it wins on pages it never saw.

Gold: labelled public pages for fees, holdings and KIDs, plus SYNTHETIC statements in seven picture conditions. A
set is fresh once, then joins tuning. Labels were drafted by Claude; the 10% human check is still open. Ranking of
methods and why each further point is hard: [ACCURACY](../ACCURACY.md).

## 9. Observability

| Question | Where |
|---|---|
| Is it up and healthy? | `/api/health/ready`: database, reading queue, disk, OCR. Settings shows it in plain words |
| Did something break? | `var/errors.jsonl` and an optional chat alert: kind, route and error type, never client text |
| What did a model do? | `var/ai-traces.jsonl`: time, tokens, guard outcome; optional self-hosted Langfuse |
| How was this figure read? | the decision trail beside each number |
| Who did what? | the activity log and its seal check |

Not built: usage charts over time and a measured latency gate (SC-16.6).

## 10. Why FeeLens, not a generic pipeline

| Option | What it gives | What it lacks for this job |
|---|---|---|
| Google Document AI / Azure DI / Textract | OCR, forms, tables | fee taxonomy, cost cascade, Swiss tariffs, evidence-to-total trace; data in their cloud |
| Claude / Gemini reading PDFs | best raw reading: 92-98% on 37 public pages (lab, 17 Dec) | client data leaves CH; no Decimal engine (LLM arithmetic); not reproducible |
| Cursor / Claude Code | a coding tool, not a pipeline | – |
| **FeeLens** | evidence per figure, deterministic costs, local | reads less than the best hosted model; every fee it misses needs a person |

A hosted reviewer can be added later, if Safe Capital decides it and masking is in place, without changing
the engine. No public Swiss/EU tool was found that extracts fees with page evidence (SOTA_SCAN;
absence of evidence, not proof).

## 11. Deployment

| Stage | Where |
|---|---|
| Demo | Oracle Always Free Zurich (`deployment/demo-server`) |
| Pilot | Safe Capital machine or Swiss VM, 4 vCPU / 16 GB, encrypted disk, backups |
| Production | Swiss VM, 8 vCPU / 32 GB, PostgreSQL; GPU only if a vision model wins the benchmark |

## 12. Open gaps

Holdings on statements of a new bank · fees on client statements · SC-5.49 fee-type mapping (223/1,270 labels typed on
24 Dec) · fax and dark photos · 10% gold check · Render on an old branch · pilot on real Swiss statements (biggest
risk) · privacy decision for any hosted model.

## 13. Critical review, 25 Dec

| Question | Verdict | Evidence, next step |
|---|---|---|
| Right shape? | yes | one node, fixed chain, no model in the number path; more services would add failure points, not accuracy |
| Benchmark sound? | mostly | sets new to the app, read once, 95% intervals, 684 combinations. Weak: labels drafted by a model, 10% human check open; no real client documents |
| Accuracy enough? | not for unattended use | below target for holdings and for fees on statements ([ACCURACY](../ACCURACY.md)). A person checks every figure |
| Efficient reading? | yes | NFR-4 |
| Efficient screens? | yes for one firm | NFR-4b; an analysis is still recomputed on each opening |
| Ready for several firms? | no | rate counters and the reading pool live in one process |
| PostgreSQL? | ready, not needed yet | one lab run: about 2.5x the throughput of SQLite at 5+ users (24 Dec). Not tested: a server on a real network |
| History complete? | yes for figures, proposals, decisions and settings | older settings values are in the activity log |
