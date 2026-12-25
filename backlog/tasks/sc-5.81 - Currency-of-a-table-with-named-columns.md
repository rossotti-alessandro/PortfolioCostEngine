---
id: SC-5.81
title: The currency of a table read with named columns
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.81-currency-column"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/299"
created_date: "2026-12-25 03:30"
updated_date: "2026-12-25 02:35"
labels:
  - extraction
dependencies: [SC-5.80]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_confirmed_columns.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: a value in EUR is never read as CHF because its table had a currency column nobody named.

## Description

### Context
Rows read with named columns (SC-5.80) took the currency of the statement, also when the row printed another one.

### User Flow Impact
The person can say which column holds the currency, and the app proposes it.

### Performance / Efficiency Impact
None.

### Proposed Approach
The currency comes from the value's own cell, then the title of the value column, then the currency column. A row that
prints another currency and none of these gets no currency and goes to review.

### Risks & Follow-ups
SC-5.82: a holding without a currency is counted as CHF in the total, and nobody can set its currency.

## Acceptance Criteria

- [x] #1 the currency column decides when it is named
- [x] #2 when it is not named, a row that prints another currency than the statement's gets none and goes to review
- [x] #3 a value column titled in one currency is in that currency
- [x] #4 a page stored sideways gives places as the page is shown
- [x] #5 columns without titles are used on their own document only

## Implementation Notes

#4 and #5 already worked; they got tests.

## Outcome

- **Status**: completed

The result of SC-5.80 on the used public pages is unchanged: 668 of 723 holdings on the pages the columns were named on.

## Issues Encountered

SC-5.82 opened for the total.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.81-currency-column | 3f8ecc8 | 2026-12-25 | currency of named tables, tests |
