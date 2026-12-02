---
id: SC-5.15
title: Background job queue for many documents at once
status: "Done"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-x9vvsh"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/102"
created_date: "2026-11-12 21:05"
updated_date: "2026-12-02 21:42"
labels:
  - extraction
  - backend
dependencies: [] # after SC-5.11 (PR #21) merges
parent_task_id: SC-5
priority: P1
paths_owned:
  - "backend/src/pce/jobs.py"
  - "backend/tests/test_jobs.py"
  - "backend/src/pce/db.py"
  - "backend/src/pce/api.py"
  - "backend/src/pce/erasure.py"
  - "frontend/src/pages/Documents.tsx"
  - "frontend/src/lib/api.ts"
  - "frontend/src/lib/types.ts"
  - "frontend/src/lib/it.ts"
  - "frontend/tests/e2e/jobs.spec.ts"
  - "docs/app/FEATURE_MAP.md"
spec_ref: docs/adr/0003-document-extraction-and-ocr.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: Uploading a full prospect pack (10 to 30 PDFs) queues each document, survives a restart,
> and shows progress, instead of extracting inside the upload request.

## Description

### Context

A real prospect brings several statements, a cost report, a price list and many KIDs. Extraction runs per
request today; PR #21 (SC-5.11) moves it off the event loop and parallelises OCR inside one document, but
there is no queue, no retry, and a restart loses work in progress.

### User Flow Impact

The analyst drops the whole pack, sees each document queued, running or done, and can leave the page.

### Performance / Efficiency Impact

Bounded workers (one per core minus one); total time for a pack dominated by OCR of scans.

### Proposed Approach

1. A small SQLite/Postgres-backed job table (no new broker for the local pilot) with status per document.
2. N worker threads or processes pull jobs; restart re-queues `running` jobs.
3. Upload returns at once; the existing progress view reads the job table.

### Risks & Follow-ups

Touches the schema (shared contract). Coordinate with SC-11.2 (Postgres).

## Acceptance Criteria

- [x] #1 A 20-document synthetic pack completes with every document done, and a restart mid-run loses no document
- [x] #2 Single-document upload behaves as before (existing pipeline tests pass)

## Implementation Notes

- New table `upload_job` (create_all adds it; no change to existing tables). Bytes wait in
  `storage/<tenant>/incoming/` and are removed once read. `jobs.py` schedules (thread pool of `doc_workers()`,
  `resume()` on API start); `api.run_job` runs the existing `ingest` in its own session, so a background read
  equals a direct upload. Errors become `rejected` with the ingest message, never document text.
- `upload(..., background=true)` returns `queued` + job ids; `GET /api/prospects/{pid}/jobs`. Default stays
  synchronous (scan dialog and API clients unchanged).
- Erasure (SC-11.11) also deletes waiting jobs and their bytes: touches privacy code, so the merge waits for
  Ale's per-PR OK (AGENTS.md rule 9).
- UI: Uploading (keep page open) vs Queued (safe to leave); rows follow jobs by polling every 1.5 s.

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-x9vvsh | f4d7227 | 2026-12-02 | Job table, reader threads, resume, erasure, tests |
| claude/project-thread-x9vvsh | 41e20a0 | 2026-12-02 | Documents page follows jobs; e2e leave and come back |
