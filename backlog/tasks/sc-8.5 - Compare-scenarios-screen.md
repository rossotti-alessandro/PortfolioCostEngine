---
id: SC-8.5
title: Compare scenarios screen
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
  - SC-8.1
  - SC-7.4
parent_task_id: SC-8
priority: P0
paths_owned:
  - "frontend/src/routes/compare/**"
spec_ref: docs/research/UX_RECOMMENDATIONS.md
rule_refs:
  - ".claude/rules/frontend.md"
---

> **One-liner**: Show current vs Safe Capital proposal side by side with honest caveats.

## Description

### Context

No compare.

### User Flow Impact

Edit proposal tariff, see annual and first-year saving and payback.

### Performance / Efficiency Impact

Recompute < 200 ms via API.

### Proposed Approach

1. Scenario cards
2. Editable tariff form
3. Comparability badge and caveats

### Risks & Follow-ups

See `docs/research/UX_RECOMMENDATIONS.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Changed-holdings saving is never labelled a fee saving
- [x] #2 Scenario history persists across reload

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_engine.py` like-for-like caveat on changed holdings ("not a like-for-like")
- #2: `tests/test_api.py::test_proposal_versioning`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
