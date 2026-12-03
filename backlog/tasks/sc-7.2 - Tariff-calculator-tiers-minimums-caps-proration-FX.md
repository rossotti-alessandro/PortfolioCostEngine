---
id: SC-7.2
title: Tariff calculator: tiers, minimums, caps, proration, FX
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
parent_task_id: SC-7
priority: P0
paths_owned:
  - "backend/src/pce/finance/tariffs/**"
  - "backend/tests/unit/finance/tariffs/**"
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs:
  - ".claude/rules/finance.md"
---

> **One-liner**: Compute custody, advisory and brokerage charges from a tariff exactly as banks bill them.

## Description

### Context

No calculator.

### User Flow Impact

Contractual fees appear when a statement lacks them, labelled contractual.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Marginal vs whole-base tiers
2. Min/max per period
3. Day-count proration
4. Dated FX
5. Jurisdiction and validity checks

### Risks & Follow-ups

See `docs/research/FEE_TAXONOMY.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Golden cases for each tier type match hand calculations to the centime
- [x] #2 Luxembourg tariff on Swiss booking is rejected

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_engine.py::test_bps_and_caps`, `test_marginal_vs_whole_base_tiers_differ`, `test_rule_minimum_with_tiers`, `test_proration_and_annualization`
- #2: `tests/test_engine.py::test_jurisdiction_mismatch_rejected`, `test_stale_tariff_rejected`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
