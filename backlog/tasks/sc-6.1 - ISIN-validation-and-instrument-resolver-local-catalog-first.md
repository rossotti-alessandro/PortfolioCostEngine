---
id: SC-6.1
title: ISIN validation and instrument resolver (local catalog first)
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
  - instruments
dependencies:
  - SC-3.1
parent_task_id: SC-6
priority: P0
paths_owned:
  - "backend/src/pce/instruments/**"
  - "backend/tests/unit/instruments/**"
  - "data/catalog/**"
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs:
  - ".claude/rules/extraction.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: Identify each holding's exact instrument and share class without leaking the portfolio.

## Description

### Context

No resolver.

### User Flow Impact

Each position shows its instrument, share class and resolution status.

### Performance / Efficiency Impact

Local lookup; external calls batched, ISIN only.

### Proposed Approach

1. stdnum ISIN check
2. Local catalog (import of the fund list)
3. Optional OpenFIGI identity lookup, ISIN only
4. Unresolved state with reason

### Risks & Follow-ups

See `docs/research/FEE_TAXONOMY.md` and the rules listed in `rule_refs`.

## Acceptance Criteria

- [x] #1 Invalid check digit rejected
- [x] #2 Name-only match never resolves a share class
- [x] #3 No request body contains quantities or values (test on the client)

## Implementation Notes

Reconciled in SC-1.5 (2026-12-03). Evidence on main, by criterion:
- #1: `tests/test_engine.py::test_isin_checksum_real_examples`
- #2: `tests/test_kid_join.py::test_kid_for_the_held_isin_is_joined_even_when_the_name_looks_like_a_share` (join by ISIN, never by name)
- #3: `tests/test_isin_registry.py::test_only_isins_leave_the_machine_and_each_is_asked_once`

## Outcome

- **Status**: completed (reconciled in SC-1.5, 2026-12-03: the work was already on main)

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| main | 004cddb | 2026-11-13 | Demo app (PR #5) squashed onto main: the code this story asked for |
