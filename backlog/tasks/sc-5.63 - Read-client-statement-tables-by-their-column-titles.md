---
id: SC-5.63
title: Read client statement tables by their column titles
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.63-statement-tables"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/207"
created_date: "2026-12-24 17:00"
updated_date: "2026-12-24 17:28"
labels:
  - extraction
dependencies:
  - SC-5.61
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_finder_statement_columns.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: balances, prices, deposits and transactions of a client statement are no longer offered as fees.

## Description

### Context
On the fresh set h14 (35 public pages, 492 fees) the app found 94.5% of the fees, but of the 124 figures it accepted on
client statements only 29 were fees. A statement prints fee words near its tables ("Transaction Costs, Fees & Charges"),
and that context was given to every figure around them.

### User Flow Impact
The analyst sees the fees of a statement without its balances and transactions.

### Performance / Efficiency Impact
None.

### Proposed Approach
Decide by the table's own column titles, not by the document type (the classifier knows only half of these pages).
Under a title such as market value, unit cost or allocation, in a table of dated movements, and in a table of sums per
period, a figure is a fee only when its own row or its column names one. A table whose title names fees keeps its rows.
A header printed over several lines is read as one; two words inside a table are no new header.

### Risks & Follow-ups
The rules were written on h11 to h14, so a new fresh set must confirm the gain. Open: a header whose two column titles
are printed as one cell ("Transaction Commissions/"), card purchases.

## Acceptance Criteria

- [x] #1 worth, movement and period columns give no fee unless the row or column names one
- [x] #2 a period table titled as fees keeps its figures
- [x] #3 no practice page loses a fee

## Implementation Notes

None.

## Outcome

- **Status**: completed

502 practice and regression pages: 14,409 of 14,697 found before and after, no page worse. On h11 to h14, the pages the
rules were written on (not a fresh result), the fees found stay the same (2,720 of 2,801) and no accepted fee is lost.
Accepted figures that are right: h14 420 of 571 -> 420 of 475 (73.6% -> 88.4%), h11 444 of 519 -> 444 of 505, h12 920 of
997 -> 920 of 995, h13 591 of 647 unchanged.

## Issues Encountered

One statement page of a sample guide now accepts 5 wrong figures instead of 1: two column titles are printed as one.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.63-statement-tables | b227ce5 | 2026-12-24 | columns of worth, movements and periods |
