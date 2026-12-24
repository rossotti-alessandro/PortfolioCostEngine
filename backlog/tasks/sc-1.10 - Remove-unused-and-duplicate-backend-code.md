---
id: SC-1.10
title: Remove unused and duplicate backend code
status: "Done"
assignee: []
owner: "Clean up FeeLens code base"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-vaop01"
pr: ""
created_date: "2026-12-24 21:22"
updated_date: "2026-12-24 21:22"
labels:
  - infra
dependencies: []
parent_task_id: SC-1
priority: P2
paths_owned:
  - backend/src/pce/extraction/local_server.py
  - backend/src/pce/extraction/{bands,grid,photo,structure,vlm_context}.py
  - backend/src/pce/finance/{isin,scenarios,tariff}.py
  - backend/src/pce/scan_upload.py
  - backend/src/pce/evaluation/**
spec_ref: CLAUDE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/extraction.md"]
---

> **One-liner**: Functions nobody calls and code written four times are gone; every figure read from 132 sample files stays identical.

## Description

### Context
Code review of 2026-12-24 (vulture, jscpd, reading): eight unused functions, a photo fallback that can never run, the
same local model call written four times, and the running app importing the evaluation package for one address check.

### User Flow Impact
None.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Delete the unused functions and the tests that only covered them.
2. `extraction/local_server.py` holds the one loopback-only model call; the app no longer imports `evaluation` for it.
3. `bands.text_cells_and_rows` replaces the block copied into `labelling/context.py`.

### Risks & Follow-ups
Touches `finance/` (deletions only, no formula in use changes). Errors found in the same review: SC-11.29. Frontend: SC-1.11.

## Acceptance Criteria

- [x] #1 The local model call exists once and refuses any address that is not this machine (tested).
- [x] #2 Facts and profile of 132 sample files are identical before and after (hash per file).

## Implementation Notes

## Outcome

- **Status**: completed
- 132 files (117 public bank, fund and insurance PDFs, 15 synthetic): 11,436 facts, hash of facts and profile identical per file.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-vaop01 | 06ce986 | 2026-12-24 | Remove unused backend code, one local model client |
