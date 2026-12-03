---
id: SC-4.2
title: Document classifier: institution, type, period, language
status: "Done"
assignee: []
owner: ""
model: ""
progress: 100
branch: ""
pr: ""
created_date: "2026-11-06 15:05"
updated_date: "2026-12-03 10:29"
labels:
  - intake
  - extraction
dependencies:
  - SC-4.1
  - SC-2.1
parent_task_id: SC-4
priority: P0
paths_owned:
  - "backend/src/pce/intake/classify/**"
  - "backend/tests/unit/classify/**"
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs:
  - ".claude/rules/extraction.md"
---

> **One-liner**: Know what each upload is so the right parser runs and the missing-documents checklist is accurate.

## Description

### Context

No classification.

### User Flow Impact

Each file shows a type chip (e.g. 'UBS CH · Annual cost report · 2025') the analyst can correct.

### Performance / Efficiency Impact

Rule-based first: keywords and layout cues on page 1-2; no model call.

### Proposed Approach

1. Rules from document_types.csv
2. Booking entity and jurisdiction detection
3. Period and valuation date
4. Unknown → review

### Risks & Follow-ups

See `docs/research/DOCUMENT_TAXONOMY.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Synthetic samples of each top-6 type classify correctly
- [x] #2 Unrecognised document is 'unknown', never forced into a type

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_pipeline.py::test_every_document_classified`, `tests/test_real_documents.py::test_p2077_documents_classified`
- #2: `tests/test_api.py::test_unrecognised_document_stays_unknown` (added in SC-1.5); `parsers.classify` returns UNKNOWN below score 2

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
| claude/project-thread-x9vvsh | d1cb4b6 | 2026-12-03 | Missing test evidence added during SC-1.5 |
