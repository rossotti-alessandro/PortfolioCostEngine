---
id: SC-7.5
title: Internal contribution margin (analyst-only)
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
  - finance
dependencies:
  - SC-7.4
parent_task_id: SC-7
priority: P1
paths_owned:
  - "backend/src/pce/finance/internal/**"
  - "backend/tests/unit/finance/internal/**"
spec_ref: docs/adr/0004-privacy-local-first.md
rule_refs:
  - ".claude/rules/finance.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: Show Safe Capital what the prospect would earn them, without it ever reaching the client.

## Description

### Context

No margin view.

### User Flow Impact

Internal page only.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Revenue minus acquisition and operating cost assumptions
2. Separate endpoint with role check

### Risks & Follow-ups

See `docs/adr/0004-privacy-local-first.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Client report payload and PDF contain no margin fields (test)
- [x] #2 Endpoint refuses non-internal role

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_api.py::test_analysis_hides_internal_and_internal_requires_role`, `test_client_report_pdf_has_no_margin_and_marks_synthetic_data` (added in SC-1.5)
- #2: `tests/test_rbac.py::test_viewer_reads_but_never_writes_or_sees_internal`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
| claude/project-thread-x9vvsh | d1cb4b6 | 2026-12-03 | Missing test evidence added during SC-1.5 |
