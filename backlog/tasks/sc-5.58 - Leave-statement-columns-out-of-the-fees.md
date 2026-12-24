---
id: SC-5.58
title: Leave statement columns out of the fees
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.58-statement-columns"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/194"
created_date: "2026-12-24 06:20"
updated_date: "2026-12-24 04:26"
labels:
  - extraction
dependencies:
  - SC-5.57
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_finder_statement_columns.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: the balance, price, quantity and value columns of a client statement are no longer shown as fees.

## Description

### Context
On client statements the finder reported whole columns as accepted fees: the running balance beside each service-fee
debit, and the price of each fund held. Found by the thread "Expand real-document tests and benchmarks".

### User Flow Impact
Fewer wrong figures to look at on statements.

### Performance / Efficiency Impact
None.

### Proposed Approach
The table's own header decides. "Quantity | Price | Value" is a holdings table, "Debit | Credit | Balance" an account's
movements. A price list titled "Preis" prints no quantity, so it is untouched. A holdings table with a fee column, and
a row that names a fee, keep all their figures.

### Risks & Follow-ups
A header broken over several lines (Edward Jones) is not recognised yet.

## Acceptance Criteria

- [x] #1 balances and holdings values give no fee; the debits beside them stay
- [x] #2 no practice page loses a fee

## Implementation Notes

Stacked on SC-5.57.

## Outcome

- **Status**: completed

502 practice and regression pages: 14,404 of 14,697 found before and after. Accepted figures that match no hand-checked
fee: 1,431 -> 1,379. The Fidelity statement page: 39 figures -> 10, all 9 real fees kept.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.58-statement-columns | 9ab851e | 2026-12-24 | statement columns left out |
