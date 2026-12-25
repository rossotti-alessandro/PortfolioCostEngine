---
id: SC-5.83
title: Holdings that match the printed total are kept
status: "In Progress"
assignee: []
owner: "Verificare se abbiamo perso accuratezza"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-6b9ijy"
pr: ""
created_date: "2026-12-25 12:00"
updated_date: "2026-12-25 11:57"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_real_documents.py
  - backend/tests/test_public_statements.py
  - data/specimens/statements/**
  - data/specimens/tools/fetch.py
  - .github/workflows/ci.yml
spec_ref: docs/EVALUATION_PROTOCOL.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: holdings that add up to the statement's own total are never swapped for others, and CI now reads four real statements on every PR.

## Description

### Context
Since PRs #265 and #267 the public Fidelity US statement is read 30 of 34, with a total of 375,858.20 instead of
278,922.20 (the app warns). The reader by column titles dropped bonds priced per 100 of face and took an asset split
for holdings, in place of rows that were right. PR #180 had broken the same file before. The scorer existed, nothing
ran it.

### User Flow Impact
Such a statement shows the right holdings and total again.

### Performance / Efficiency Impact
None in the app. About one more minute in the backend CI job.

### Proposed Approach
1. `_may_replace` in `parsers.py`: keep the rows read by column order when only they add up to the printed total.
2. A synthetic look-alike test, which always runs.
3. `test_public_statements.py` runs the scorer on the four public statements; CI downloads them by hash, with a cache.

### Risks & Follow-ups
If a publisher removes or changes a file, CI warns and skips that statement; the synthetic test still blocks.

## Acceptance Criteria

- [ ] #1 Fidelity US sample: 34 of 34 holdings, total 278,922.20
- [ ] #2 The tests fail on the code before this story
- [ ] #3 Other statement sets read the same as before

## Implementation Notes

## Outcome

- **Status**: 

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
