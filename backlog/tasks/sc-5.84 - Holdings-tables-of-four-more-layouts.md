---
id: SC-5.84
title: Holdings tables with the quantity first, bond prices, two years or no titles
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.84-holdings-layouts"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/306"
created_date: "2026-12-26 11:20"
updated_date: "2026-12-26 11:36"
labels:
  - extraction
dependencies: [SC-5.83]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_holdings_reader.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: the largest groups of holdings the app missed on public client reports are now read.

## Description

### Context
On h20, h21 and h22 the app read 189 of 295 holdings. Most of the others stood in a few kinds of tables.

### User Flow Impact
More rows of a statement are filled in without an analyst.

### Performance / Efficiency Impact
A page without titles that proves nothing is read a second time with the titles of the page before. Not measurable.

### Proposed Approach
A row still counts only when the page's own figures prove it. New is how the columns are found:
- the quantity before the name, thousands printed with a thin space
- "Accrued Interest" printed under the value title of a bond table
- two dates side by side: only the later set is held
- a table that goes on over the page without its titles, and sections of one row
- a name beside a code, over three lines, or with a coupon inside; a row never takes the name of an unproven one

### Risks & Follow-ups
Tables that are pictures, and rows that print neither a price nor a total, still need the analyst (SC-5.80).

## Acceptance Criteria

- [x] #1 each layout has a synthetic test
- [x] #2 no page of the public sample documents loses a holding
- [x] #3 the closed documents are read once with the frozen reader, totals only

## Implementation Notes

h18 to h22 are used sets: their numbers are a regression check, not an accuracy claim.

## Outcome

Whole documents of h20 to h22, table model off: 266 of 295 holdings (189 before), 5 wrong of 271 read (9 of 198
before). 2,665 more pages of public documents: no holding lost.

The seven closed documents, read once page by page, totals only: 63 of 81 holdings (main 51), 2 wrong in both.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.84-holdings-layouts | 7eb471e8 | 2026-12-26 | Reader and tests |
