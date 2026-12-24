# FeeLens system design

Status: reference design, 2026-12-02 (SC-16.1). Describes the system as it is on `main` and the target where
the two differ; every gap links to a backlog story. Numbers are dated and say whether they are lab
measurements or the app on `main`. Engineering view, not legal or tax advice.

Read with: [SOURCES_OF_TRUTH.md](../SOURCES_OF_TRUTH.md) (which document decides what),
[COST_PROTOCOL.md](../research/COST_PROTOCOL.md) (the cost method in full),
[EXTRACTION_STRATEGY.md](../research/EXTRACTION_STRATEGY.md) (why the reader is built this way),
[EXPERT_AGENT.md](../research/EXPERT_AGENT.md), ADRs 0001 to 0004.

## 1. What the system does, in one paragraph

An analyst uploads a prospect's documents (statements, cost reports, contracts, price lists, KIDs, trade
lists, phone photos of paper). FeeLens reads every page, finds every holding, fee and rate with the page
and box it was printed in, checks each value a second way, and builds one book of accounts, positions and
transactions. It then cascades through the cost layers (service, custody, trading, product, structured,
implicit, wrapper, financing, tax, one-off), fills each cost from the best available source, never counts
a cost twice, and shows three numbers: **proven cost**, **estimated cost** and the **implicit cost range**,
plus the list of what is still missing. The same holdings are priced under the alternative proposal. Every
number on every screen opens a trace down to the highlighted line on the source page.

**Product rules that shape every design choice:** no source, no verified figure; missing is never zero;
no comparable service, no savings claim; no model ever writes a number.

## 2. Context

```mermaid
flowchart LR
  A[Analyst / senior reviewer<br/>browser, phone camera] -->|HTTPS, session cookie, 2-step sign-in| F[FeeLens]
  F -->|ISIN only| R1[GLEIF / ESMA FIRDS / OpenFIGI<br/>instrument type]
  F -->|currency pair + date| R2[ECB / SNB<br/>reference FX, SARON/ESTR/SOFR]
  F -. optional, off by default .-> L[Local LLM server<br/>Ollama / llama.cpp on 127.0.0.1]
  F -->|PDF| C[Client report EN / IT]
  P[Prospect] -->|hands over documents| A
```

- Only ISINs, currency codes and dates leave the machine (ADR 0004, Ale's decision 2026-11-25). No client
  content goes to any external AI, OCR or search service. A hosted model is refused unless the
  organisation sets `PCE_ALLOW_EXTERNAL_AI=true` **and** local name masking (SC-11.9) is installed.
- Bank sites that block bots (UBS, Credit Suisse, BancaStato) are not worked around.

## 3. Containers and components

```mermaid
flowchart TB
  subgraph Browser
    UI[React SPA<br/>CRM, Documents, Review, Costs dashboard,<br/>Compare, Report, Trace dialog]
  end
  subgraph API["FastAPI process (pce.api)"]
    AUTH[auth, RBAC, tenant scope<br/>security.py, permissions.py]
    INT[intake<br/>MIME sniff, size and page caps,<br/>hash dedupe, photo → PDF]
    ORCH[extraction orchestrator<br/>extraction/documents.py]
    AN[analysis<br/>analysis.py: merge, book of record,<br/>cascade, checks, scenarios]
    FIN[finance engine<br/>ledger, tariff, scenarios, fx, implicit]
    REP[report.py<br/>client-safe PDF]
    RP[review_points.py<br/>ranked analyst checks]
  end
  subgraph Workers["Process pool (spawn), N = cores ≤ 4"]
    RD[layout.read_pdf<br/>text layer or OCR per page]
    FD[finder + type parsers]
    VF[verify<br/>second reading, arithmetic]
  end
  DB[(SQLite now / PostgreSQL target<br/>prospect, document, fact, review,<br/>account, instrument, position, transaction,<br/>audit_event, audit_seal)]
  FS[(file store, per tenant)]
  REF[(reference data<br/>taxonomy CSV, tariffs, FX cache)]
  UI --> AUTH --> INT --> ORCH --> Workers
  ORCH --> DB
  INT --> FS
  AN --> FIN
  AN --> DB
  AN --> REF
  UI --> AN
  UI --> REP
  AN --> RP
```

| Component | Code | Responsibility | Never does |
|---|---|---|---|
| Intake | `api.py` upload route, `scan_upload.py`, `extraction/photo.py` | type sniffing, caps (200 pages, 30 photos, 40 MP), SHA-256 dedupe, photo cleanup (perspective, light, rotation) | trust the file name or extension |
| Reader | `extraction/layout.py` | per page: text layer if ≥ min chars, else OCR (RapidOCR PP-OCR ONNX, Tesseract fallback) with word boxes | guess a value |
| Finder | `extraction/finder.py` | every rate and amount, linked to its label by page geometry (row label over wrapped lines, column header, section path) | use an LLM |
| Type parsers | `extraction/parsers.py` | document-type readers (statement, ex-post report, KID, tariff, trades) producing typed facts | invent a fee absent from the page |
| Verifier | `extraction/verify.py`, `revalidate.py` | second independent reading of the value's pixels, arithmetic and plausibility checks; disagreements go to `needs_review` | correct or drop a value |
| Expert agent | `extraction/expert.py` | on demand, per document: proposes confirm / correct / new for doubtful items, with tools `lines`, `reread`, `sum` | supply a number or box; change a total |
| Analysis | `analysis.py`, `book_of_record.py` | merge documents idempotently, build the book, cascade costs, checks, missing-document requests | float arithmetic |
| Finance | `finance/*` | Decimal ledger, inclusion graph, tariffs (jurisdiction + dates), FX, implicit range, scenarios | serialise internal margin to a client payload |
| Trace | `api.compute` evidence, `frontend/src/components/Trace.tsx` | result → computation → line → highlighted page box | show a number without its evidence |

## 4. End-to-end flow

```mermaid
sequenceDiagram
  autonumber
  participant U as Analyst
  participant API as API
  participant W as Worker pool
  participant DB as DB
  U->>API: upload files / photos (drag and drop or camera)
  API->>API: sniff type, caps, SHA-256 dedupe, photo → PDF
  API->>W: extract(file) (one process per document)
  W->>W: route each page: text layer | OCR (pages in parallel)
  W->>W: finder + type parser at the same spot (two linkers)
  W->>W: verify: re-read value crop, arithmetic, plausibility
  W-->>API: facts (value, unit, ccy, label, page, bbox, engine, confidence, review)
  API->>DB: document + facts, audit event
  U->>API: open Costs (GET /analysis)
  API->>API: merge → book of record → cascade → checks → scenarios
  API-->>U: dashboard payload with inline evidence per atom
  U->>U: click any number → Trace (computation → line → page box)
  U->>API: accept / correct / reject a doubtful value (reason, history)
  API-->>U: recomputed totals (same snapshot hash ⇒ same result)
```

Stages, inputs and outputs:

| # | Stage | Output contract | Failure mode handled |
|---|---|---|---|
| 1 | Intake | `document` row, stored file, hash | duplicate upload returns the existing document; encrypted or broken PDFs refused with a reason |
| 2 | Read | `PageInfo[]`: lines, cells, word boxes, engine, confidence | blank page, sideways photo, dark photo, embedded scan (SC-5.12 open) |
| 3 | Find and parse | `fact[]` of kinds holding, total, fee, rate, kid_cost, tariff_band, transaction, fee_mention | label far from value, wrapped rows, multi-column tariffs |
| 4 | Verify | `fact.extra.review = {status, reasons}` | OCR drops decimal point, readers disagree, rows do not add up to the printed total |
| 5 | Review (human) | `review` rows with reason and history | four-eyes approval for client release |
| 6 | Merge | one book: accounts, instruments (ISIN, type from FIRDS/OpenFIGI), positions, transactions | the same statement twice, lots of one ISIN, two banks |
| 7 | Cascade | fee atoms with layer, measurement, incidence, evidence, parent | missing KID, unconverted currency, period shorter than 28 days |
| 8 | Totals and range | proven, estimated, implicit range, unknown list | negative fee totals, unknowns (never zero) |
| 9 | Scenarios | same holdings vs changed holdings, payback | no comparable service ⇒ no saving claim |
| 10 | Present | Costs dashboard, Compare, Report PDF EN/IT, trace | client payload never contains internal margin (tested) |

## 5. The cost cascade: explicit and implicit costs

The engine walks the layers of `data/taxonomy/fee_taxonomy.csv` in a fixed order. For every cost that
applies to a position or an account it takes the **best available source**, in this order, and records which
one it used:

| Tier | Measurement | Example | Counted in |
|---|---|---|---|
| 1 | `observed` | debit on the cash statement, line of the ex-post report | proven total |
| 2 | `contractual` | the client's own mandate or individual tariff applied to the assets | proven total |
| 3 | `public_tariff` | the bank's public price list for the booking entity and date | estimated total |
| 4 | `estimated` | KID ongoing charge × holding value; FX margin from trades vs ECB fixing | estimated total |
| – | `maximum` | "entry charge up to 3%" | shown, never counted |
| – | `illustrative` | KID costs-over-time example | shown, never counted |
| – | `unknown` | applies, no evidence (amount `None`) | listed as a gap with the document that would close it |
| – | `not_applicable` | no Lombard loan | not shown as a gap |

```mermaid
flowchart TD
  H[Book of record:<br/>accounts, positions, transactions] --> L1[L1 service: management, advisory, all-in, EAM]
  L1 --> L2[L2 custody and account]
  L2 --> L3[L3 trading: brokerage, ticket, FX commission]
  L3 --> L4[L4 funds and ETFs: OCF incl. AMF, transaction costs, performance fee]
  L4 --> L5[L5 structured products: issuer margin, running fee]
  L5 --> L6[L6 implicit: FX margin vs ECB, cash drag vs SARON/ESTR/SOFR, spreads]
  L6 --> L7[L7 insurance wrapper]
  L7 --> L8[L8 financing, shown apart]
  L8 --> L9[L9 taxes: VAT, stamp duty]
  L9 --> L10[L10 one-off and switching]
  L10 --> T{Totals}
  T --> P[Proven: observed + contractual]
  T --> E[Estimated: + public tariff + modelled]
  T --> R[Implicit range low–high, never added to the headline]
  T --> G[Gaps: unknown list + requests to the bank]
```

**Explicit costs** (billed: L1, L2, L3, L9, L10) come from debits, reports and tariffs. **Embedded costs**
(L4, L5, L7) come from the product's own disclosure, matched on exact ISIN and share class.
**Implicit costs** (L6) are estimated from market references and shown as a range beside the totals:

| Implicit cost | Method on `main` | Source of the reference |
|---|---|---|
| Cash drag | [0, 12-month average reference rate × cash balance] | SNB data portal (SARON, ESTR, SOFR, SONIA, TONA) |
| FX margin | abs(applied rate − ECB reference) × converted amount, per trade | ECB data API, ISIN-free |
| Swiss stamp duty (client half) | 0.075% CH/LI, 0.15% foreign, XS exempt, per trade | SRC-CH-STG (statute to confirm) |
| Bid/ask spread, dealer mark-up | not estimated yet (SC-16.4) | needs quote data or a published spread table |

Rules that keep the cascade honest (all tested, `backend/tests/test_cost_edge_cases.py`): an AMF inside
an OCF counts once (1.08%, not 1.83%); an all-in fee replaces custody and brokerage; the same fee in the
ex-post report and on the cash statement is one atom with two evidences; repeated debits of one fee are
summed, not collapsed; reports shorter than 28 days are a lower bound, not annualised; a reversed period
or a negative fee total is a failed check, not a lower total; a foreign fee without a rate is `unknown`.

## 6. Grounding and provenance

Every value carries its evidence from the first read to the last screen:

```mermaid
flowchart LR
  K[KPI on dashboard<br/>e.g. all-in CHF 20,947.72] --> C[computation<br/>sum of atoms, rate × base, FX]
  C --> A[fee atom<br/>layer, measurement, parent]
  A --> F[fact<br/>value as printed, Decimal, unit, ccy]
  F --> B[evidence<br/>doc, page, bbox / sheet+cell / URL,<br/>engine, confidence, review]
  B --> PG[source page image<br/>box highlighted]
```

- **Evidence record** (inline on every atom in the analysis payload): fact id, document, page, bbox,
  sheet and cell for spreadsheets, snippet as printed, engine, confidence, status, role (`value`, `basis`,
  `fx_rate`). Product costs cite both the KID rate and the statement holding they were applied to.
- **Determinism**: a snapshot hash of the inputs is stored with every approval; the same inputs always give
  the same totals (no model in the number path, Decimal only, rounding once at presentation).
- **Audit**: every upload, review decision, approval and export is an `audit_event`, sealed in a hash
  chain (`audit_seal`).
- **External references** (FX, rates, instrument type) are cached with their URL and date, and cited like
  a document.

## 7. Machine learning and deep learning: what is used where, and why

Principle: models **read** and **rank**; deterministic code **decides** and **computes**. Every model was
measured on our benchmarks before it entered the app.

| Job | Method in the app | Alternatives measured | Result (date, lab or app) | Decision |
|---|---|---|---|---|
| Text of born-digital pages | pdfplumber text layer with char boxes | Docling layout, VLMs | exact, 0.25 s/page (lab 2026-11-11) | keep |
| OCR of scans and photos | RapidOCR (PP-OCRv4 DB detector + SVTR recogniser, ONNX, CPU) | Tesseract 5 LSTM, PaddleOCR-VL, Docling, Nemotron, Falcon | line F1 0.86 vs Tesseract 0.69 (lab 2026-11-14); fees on phone photos 100% (app, 2026-11-26) | RapidOCR default, Tesseract fallback |
| Photo cleanup | Otsu page outline, perspective warp, light flattening, orientation by OCR confidence | none needed | sideways photos 0 → 100% holdings (app, 2026-11-26) | keep |
| Label linking | geometry finder + type parsers (two linkers at the same spot) | layout-model regions, table structure (SLANet), VLM anchored | recall 92% vs regions +0.01 F1, VLM 66% at 57 s/page (lab 2026-11-11) | keep; table structure is the next lever |
| Value verification | second reading of the value crop (Tesseract 400 dpi) + arithmetic | Jev misread detector (gradient boosting on OCR features) | AUROC 0.91 vs 0.68 at ranking wrong values (lab 2026-11-13) | ranking for review order |
| Reviewer for doubts | expert agent on a local LLM, on demand, guarded | Qwen3-4B critic in drop mode, hosted VLM | drop mode lost 175 real fees; flag-only kept recall; hosted VLM ~98% recall, 1% wrong (lab, public pages only) | flag-only, never drops; hosted needs privacy OK |
| Personal data masking | regex + checksums for IBAN, AHV, accounts; GLiNER2 for names and addresses | Presidio, spaCy | 99% names on synthetic set (lab, PR #90 open) | wire into exits (SC-11.5) |
| Instrument type | ESMA FIRDS and OpenFIGI by ISIN | name heuristics | 137/137 right on the benchmark ISINs (app, 2026-11-25) | keep |

Why no end-to-end model reads the numbers: a VLM or LLM that writes values cannot point to the box it
read, can produce a plausible wrong digit with full confidence, and costs 4 to 200 times more time per page
on CPU. Our measured wrong-unflagged rate is 0% in every realistic condition (app, 2026-11-26); a model in
that path would have to beat it, not only recall.

## 8. Multi-agent orchestration

The orchestrator is a **deterministic DAG**, not a free-running LLM planner. Agents are specialists with
narrow tools and hard guards; the pipeline is the reader and the analyst is the final authority.

```mermaid
flowchart LR
  O[Orchestrator<br/>documents.py + analysis.py<br/>fixed DAG, retries, timeouts] --> R1[Reader agent<br/>text layer / OCR per page]
  O --> R2[Linker agents<br/>finder ∥ type parser]
  R1 --> R2
  R2 --> V[Verifier agent<br/>second reading + arithmetic]
  V -->|agree| ACC[accepted facts]
  V -->|disagree / doubt| Q[review queue, ranked]
  Q -->|analyst asks| X[Expert agent<br/>local LLM, ≤ 4 steps,<br/>tools: lines, reread, sum]
  X --> G[guards: figure must be printed on the cited row,<br/>no number from the model, missing ≠ 0]
  G --> PR[proposal beside the value]
  PR --> HU[Analyst decides]
  ACC --> M[Merge + cascade agents<br/>deterministic code]
  HU --> M
```

Why this shape (evidence from the workflow arena, SC-5.10, 63 pages, 899 fees, lab 2026-11-12):

| Workflow | Recall | Wrong accepted | Review load | Time/page |
|---|---|---|---|---|
| finder + verify (app default) | 90% | 5.9% | low | 1.5 s |
| + LLM critic that may drop values | 71% | lower | low | +40 s |
| + LLM critic, flag only | 90% | 4.5% | 39% | +40 s |
| two readers must agree (finder+verify vs PaddleOCR-VL) | 91% | **0%** | 62% | +53 s |

An agent allowed to drop or write values lost real fees; agreement between two independent readers is what
removes confident errors. The target orchestration therefore adds a **second reader only where the first
is unsure** (scans, low confidence, failed arithmetic) and never a writer.

## 9. RAG: revisited with evidence

Decision on 2026-11-11 was "no RAG in the number path". Re-checked on 2026-12-02 against current data:

| Question | Evidence | Answer |
|---|---|---|
| Do we need retrieval to find costs in a document? | statements are 2 to 40 pages, uploads capped at 200 pages, the finder reads every page at 0.25 s/page digital and the parallel reader does a 50-page scan in 22 s | **No**: a full read sees every fee line; retrieval can only lose some (recall risk) |
| Can a retrieved passage + LLM answer replace the extractor? | answers cannot cite a box; model may compose numbers; fails "no model writes a number" | **No** |
| Where would retrieval help? | (a) analyst questions across a prospect's documents ("where is custody mentioned?") answered as links to boxes; (b) locating the cost section of a 100 to 400 page prospectus before the finder; (c) mapping an unseen fee label to the taxonomy by nearest known labels (EN/DE/FR/IT) | **(a) shipped**: SC-16.5, then keywords + local embeddings + local reranker, measured (SC-21.4, [QA_SEARCH.md](../research/QA_SEARCH.md)); (b), (c) later, local only |

Adoption gate for any retrieval step: on the specimen corpus it must keep ≥ 99.5% of gold fee lines that
a full read finds, and cut latency or review load measurably. Index local only (no client text to
external embedding services, ADR 0004).

## 10. Parallelism and latency

Concurrency model on `main`:

- **Pages in parallel** inside a document: OCR pages run on `ocr_workers()` threads (cgroup-aware, 1 to 4),
  Tesseract single-threaded per call (`OMP_THREAD_LIMIT=1`, without it parallel Tesseract busy-waits).
- **Documents in parallel**: a spawn-context process pool (`PCE_DOC_WORKERS`, default = OCR workers), one
  shared OCR semaphore so pages and documents together never oversubscribe the CPU.
- **Requests stay responsive**: the upload route is a sync `def` (runs in the thread pool), so one long OCR
  never freezes other requests.
- **Analysis** is recomputed from facts on each read; cached per snapshot hash in the target design.

Latency budget (CPU only, 4 cores; measured values are app on `main` unless marked):

| Step | Budget p50 | Budget p95 | Measured | Notes |
|---|---|---|---|---|
| Upload + intake per file | 0.2 s | 1 s | < 0.2 s | hash, sniff, store |
| Read, born-digital page | 0.05 s | 0.2 s | ~0.03 s | 1.0 s for 50 pages |
| Read, scanned page / photo | 3 s | 10 s | ~5 to 10 s per page; 50-page scan 22 s on 4 workers | dominated by OCR |
| Find + parse + verify per page | 0.3 s | 1.5 s | 0.25 s finder, verify adds one crop OCR per page | |
| Analysis (cascade, scenarios) per prospect | 0.5 s | 2 s | 0.006 s (2 banks, 31 positions, 51 cost lines) | SC-16.3 |
| Dashboard first paint after upload | 2 s | 5 s | 0.6 s | SC-16.3 browser run |
| Full prospect pack, digital (10 docs) | 10 s | 30 s | 16 docs (2 to 3 pages each): 35 s offline in one process under load | in the app see the next row; per-stage split is SC-16.6 |
| Full prospect pack incl. 10 photographed pages | 60 s | 120 s | 17 files incl. a photographed statement: 24.4 s in the app | SC-16.3 browser run, idle 4-core machine |
| Expert agent per doubtful item (local 4B model) | 20 s | 60 s | ~40 s/page (lab) | on demand only |

Throughput target for the pilot: 20 prospects per analyst-day, most time spent on review, not waiting.
Gap: uploads are processed in the request; a job queue with progress events is SC-5.15.

## 11. Requirements

### Functional

| Id | Requirement | Status on `main` |
|---|---|---|
| FR-1 | Upload PDF, XLSX/XLS/CSV, JPEG/PNG photos and camera scans; drag and drop; many files at once | done |
| FR-2 | Read born-digital, scanned and photographed pages in EN, DE, FR, IT | done |
| FR-3 | Extract holdings (ISIN, quantity, value, currency), totals, fees, rates, KID costs, tariffs, trades with page + box | done |
| FR-4 | Flag doubtful values with a reason; never drop or correct silently | done |
| FR-5 | Analyst review: accept, correct, reject with reason and history; four-eyes approval | done |
| FR-6 | Merge many documents and banks idempotently into one book of record | done |
| FR-7 | Cascade all ten cost layers; proven, estimated and implicit range; unknown list | done (spreads open, SC-16.4) |
| FR-8 | Same-holdings and changed-holdings comparison with the proposal; payback | done |
| FR-9 | Dashboard: key numbers first, details on demand; every number opens its trace | done; one-screen summary refined in SC-16.3 |
| FR-10 | Client report PDF in EN and IT, no internal margin | done |
| FR-11 | Missing-document requests (FinSA letter to the bank) | partial (requests list; letter open) |
| FR-12 | CRM home: contacts, pipeline, activity | done |

### Non-functional

| Id | Quality | Target | How measured | Status (date) |
|---|---|---|---|---|
| NFR-1 | Wrong value shown without a flag | ≤ 0.5% digital, ≤ 1% scans/photos | realistic benchmark, `pce.evaluation.realistic` | 0% every condition (2026-11-26) |
| NFR-2 | Fee recall, digital | ≥ 98% | realistic + ocrbench | 100% realistic; 87-90% real public pages (2026-11-14) |
| NFR-3 | Fee recall, scans and photos | ≥ 95% | realistic | office scan 100, phone 100, dark photo 87.5, fax 46.9 (2026-11-26) |
| NFR-4 | Number reading on outside data | report, no tuning | public-dataset benchmark (SC-16.2) | FinTabNet 71.3%, CORD 81.0% (2026-12-02); low resolution is the main loss |
| NFR-5 | Latency | section 10 budgets | per-stage timings | partly measured |
| NFR-6 | Privacy | no client content leaves; ISIN-only lookups | egress tests, ADR 0004 | enforced in code paths; single egress guard SC-11.5 open |
| NFR-7 | Tenant isolation | no cross-tenant read | test per query | done |
| NFR-8 | Auditability | every number traceable; hash-chained audit | trace E2E test "11 trace" | done |
| NFR-9 | Reproducibility | same inputs ⇒ same totals | snapshot hash | done |
| NFR-10 | Security | 2-step sign-in, RBAC, secure cookies, upload caps | `docs/app/SECURITY.md`, tests | done for pilot scope |
| NFR-11 | Availability (pilot) | single node, daily encrypted backup, restore tested | pilot kit SC-11.6 | blocked on pilot machine |
| NFR-12 | Maintainability | gate green on every PR; typed; Decimal-only finance | `scripts/local-gate.sh` | done |
| NFR-13 | Usability | simple: key numbers first, details behind (i); EN and IT | UX review, E2E screenshots | done |

## 12. Benchmarks and quality gates

| Benchmark | Data | What it proves | Latest (date, lab/app) |
|---|---|---|---|
| Specimen corpus | 395 public bank PDFs, 289 institutions, EN/DE/FR/IT | coverage across real layouts | `data/specimens/RESULTS.md` |
| ocrbench fee pages | 63 real public pages, 813 hand-checked fees | fee recall on real documents | 87-90% found, 91% unseen pages; ~7% of verified figures wrong (app, 2026-11-14) |
| Realistic statements | 18 SYNTHETIC statements × 7 conditions, real ISINs and KIDs | holdings, fees, totals, PII under bad pictures | section 11 NFR-1..3 (app, 2026-11-26) |
| Public datasets (new) | FinTabNet tables (CDLA-Permissive-1.0), CORD receipt photos (CC-BY-4.0) | number reading on independent outside data | RapidOCR exact numbers: FinTabNet 71.3% (75.7% at 3x), CORD amounts 81.0%, totals 84%; Tesseract 36% on both (2026-12-02, `docs/research/PUBLIC_DATASET_BENCHMARK.md`) |
| Cost edge cases | 33 cases + Hypothesis properties | ledger invariants | `backend/tests/test_cost_edge_cases.py`, green on every PR |
| End to end | one SYNTHETIC prospect pack through the browser | upload → dashboard → trace | 17 files, CHF 54,638.47 = engine (2026-12-02; about CHF 9,300 too low, 16 files now CHF 63,873.52, SC-5.62; `docs/research/E2E_RUN.md`) |

Gates: `./scripts/local-gate.sh` (lint, types, unit, integration, E2E, secret scan) on every PR; the
realistic benchmark gates in `pce/evaluation/realistic/__main__.py`; wrong-unflagged ≤ 1% is the
non-negotiable one.

## 13. Deployment

| Topology | Use | Data | Status |
|---|---|---|---|
| Render free (Frankfurt) | public demo, SYNTHETIC only | ephemeral SQLite | live, deploys an old branch until Ale switches it |
| Pilot machine at Safe Capital (docker compose, encrypted volume, backups) | supervised pilot on real documents | local, encrypted | kit ready, walkthrough pending (SC-11.6) |
| Swiss host, PostgreSQL, OIDC + MFA | production | Swiss data centre | planned (SC-11.2) |

## 14. Gaps and roadmap (epic SC-16)

| Story | Gap |
|---|---|
| SC-16.1 | this document |
| SC-16.2 | public-dataset benchmark of the reader (FinTabNet, CORD) |
| SC-16.3 | automated end-to-end run to the dashboard, fixes found on the way |
| SC-16.4 | bid/ask spread and bond mark-up estimate in the implicit range |
| SC-16.5 | local retrieval for analyst questions and long prospectus sections, behind the adoption gate of section 9 |
| SC-16.6 | per-stage timings in the pipeline view and a latency gate |
| SC-16.7 | screenshots and cropped scans keep their shape (found by SC-16.2) |
| SC-16.8 | KID transaction costs printed above their wrapped label (found by SC-16.3; 36 → 122 of 149 public KIDs) |

Existing stories that the design depends on: SC-5.15 job queue, SC-5.12 embedded scans, SC-7.13 source tiers
and per-figure confidence, SC-11.5 egress guard, SC-11.9 PII model wired into exits, SC-11.2 PostgreSQL and SSO.
