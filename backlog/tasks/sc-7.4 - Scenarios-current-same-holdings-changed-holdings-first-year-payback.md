---
id: SC-7.4
title: Scenarios: current, same holdings, changed holdings, first year, payback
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
  - SC-7.1
  - SC-7.2
parent_task_id: SC-7
priority: P0
paths_owned:
  - "backend/src/pce/scenarios/**"
  - "backend/tests/unit/scenarios/**"
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs:
  - ".claude/rules/finance.md"
---

> **One-liner**: Compare today's all-in cost with a Safe Capital proposal honestly and reproducibly.

## Description

### Context

No scenarios.

### User Flow Impact

Compare screen with annual and first-year savings, payback and comparability caveats.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Editable proposal tariff
2. Same-holdings vs changed-holdings separation
3. One-off costs and payback
4. Versioned snapshots

### Risks & Follow-ups

See `docs/research/FEE_TAXONOMY.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Synthetic demo case: current, same-holdings, changed-holdings, first-year and payback match a hand calculation committed next to the test
- [x] #2 Negative saving shown as negative

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_engine.py::test_kit_regression_figures`, `test_saving_bounds_follow_completeness`, `test_switched_products_change_product_cost`; e2e `feelens.spec.ts` 05 and 06
- #2: `tests/test_engine.py::test_negative_saving_has_no_payback`, `tests/test_api.py::test_report_never_calls_a_dearer_proposal_a_saving`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
