---
id: SC-5.72
title: Read holdings by their arithmetic when the column titles do not help
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.72-more-holdings-layouts"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/267"
created_date: "2026-12-24 22:42"
updated_date: "2026-12-24 22:50"
labels:
  - extraction
dependencies: [SC-5.70]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/tests/test_holdings_reader.py
  - docs/research/GOLD_SET.md
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a holdings table is recognised by its own figures (quantity times price gives the value on several rows), in any language and without known column titles.

## Description

### Context
The first reader (SC-5.70) found 37 of 159 holdings on pages it was not written for, 1 of 78 on the set h18. It needs a
title it knows above each column.

### User Flow Impact
More holdings appear without typing them in.

### Performance / Efficiency Impact
A few milliseconds a page, no model.

### Proposed Approach
Where the titles say too little, look for three columns where the first two multiply to the third, to the last printed
digit, on at least three rows. Two such readings of the same rows (cost and market value) prove neither. Lists of
movements are left out. Titles also learn: a date in a title, a purchase price, two balances of different dates, names
without a title before the code.

### Risks & Follow-ups
- More holdings enter the portfolio value.
- Not read: miniature pages with scattered letters, trust accounts with a book value and a market value only.

## Acceptance Criteria

- [x] #1 with all quantity, price and value titles hidden, holdings are still found on practice pages, none wrong
- [x] #2 no false holding on 722 other public pages
- [x] #3 the practice part does not get worse

## Implementation Notes

None.

## Outcome

- **Status**: completed

With the titles hidden: 84 of 164 holdings, 0 wrong (practice part and h18). With titles: practice 85 of 86, h18 1 -> 50
of 78 (h18 was used to write this, so it is no fresh number). The next claim needs a new set.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.72-more-holdings-layouts | 700cbe0 | 2026-12-24 | arithmetic reader, dated titles, tests |
