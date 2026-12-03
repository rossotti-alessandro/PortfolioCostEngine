---
id: SC-8.7
title: Internal analyst page: margin and decision gates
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
  - ui
dependencies:
  - SC-7.5
  - SC-8.1
parent_task_id: SC-8
priority: P1
paths_owned:
  - "frontend/src/routes/internal/**"
spec_ref: docs/adr/0004-privacy-local-first.md
rule_refs:
  - ".claude/rules/frontend.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: Give Safe Capital the commercial view in a separate, clearly internal screen.

## Description

### Context

No internal view.

### User Flow Impact

Margin and go/no-go gates; insufficient evidence blocks a verdict.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Separate layout and route guard
2. Insufficient-evidence gate

### Risks & Follow-ups

See `docs/adr/0004-privacy-local-first.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Route not reachable from the client report
- [x] #2 Insufficient evidence shows 'cannot decide' instead of a verdict

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: Internal page is a separate analyst route; client report never fetches `/internal` (frontend rule 10, `test_rbac`)
- #2: `tests/test_engine.py::test_internal_economics_blocks_on_missing_evidence`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
