---
id: SC-7.1
title: Fee ledger and inclusion graph (no double counting)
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
  - SC-3.1
parent_task_id: SC-7
priority: P0
paths_owned:
  - "backend/src/pce/finance/ledger/**"
  - "backend/tests/unit/finance/ledger/**"
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs:
  - ".claude/rules/finance.md"
---

> **One-liner**: Store every cost as an evidenced atom and sum only what is not already included elsewhere.

## Description

### Context

Kit had a reference fee_engine.py with no inclusion graph persistence.

### User Flow Impact

Cost totals are trustworthy and explainable line by line.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Atom store keyed by economic event
2. Inclusion and replacement edges
3. Totals as 'at least X + unknowns'

### Risks & Follow-ups

See `docs/research/FEE_TAXONOMY.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 AMF-in-OCF and wrap-replaces-custody property tests
- [x] #2 Report-vs-cash duplicate collapses to one atom with two evidences
- [x] #3 Unknown never becomes 0 in any total

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_engine.py::test_amf_inside_ocf_counts_ocf_only`, `test_all_in_fee_custody_not_added`; Hypothesis property test in `tests/test_cost_edge_cases.py`
- #2: `tests/test_engine.py::test_fee_report_and_cash_debit_counted_once_and_mismatch_flagged`
- #3: `tests/test_engine.py::test_missing_is_not_zero`, `test_unknown_with_amount_is_rejected`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
