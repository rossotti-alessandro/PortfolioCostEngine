---
id: SC-5.99
title: Each holding is counted once, at its latest date and its market value
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.99-counted-twice"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/347"
created_date: "2027-01-02 11:10"
updated_date: "2027-01-02 11:41"
labels:
  - extraction
dependencies: [SC-5.98]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/lots.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/proposals.py
  - backend/tests/test_counted_twice.py
  - frontend/src/lib/it.ts
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: purchase lots, last year's list and book values no longer add to what the client holds.

## Description

### Context
The blind set h34 (7 documents, 362 holdings, read once with main 6b70c2b7) gave 165 holdings counted right and 107 counted wrong. Most
wrong ones were the same wealth counted twice: one statement showed 10.4 million instead of 7.1. One document of 56 holdings gave nothing,
because its text layer names no real letters.

### User Flow Impact
- Numbered purchase lots ("LOT 1") below their holding are not holdings of their own, also when they go on over the page.
- When a report prints the same list at two dates, only the later one counts, and the document says so.
- Beside a market value, a book value or cost is never taken. Titles of the page before do not apply to a list of single amounts.
- A page whose letters cannot be decoded is read as a picture, and its figures wait for the usual OCR check.
- A row counted today that the row model finds almost surely wrong waits for a person, in no total until accepted.
- Purchases and redemptions of the year are not proposed. A list with a ticker for each product is read without a title saying "security".

### Performance / Efficiency Impact
None measurable. A document without readable letters takes the time of a scan.

### Proposed Approach
- `lots._without_numbered`, `parsers._without_earlier_lists`, `holdings._latest`, `layout._has_text`, `proposals.doubtful`

### Risks & Follow-ups
- two lists count as the same one when a third of the products come back; two different accounts at two dates stay both
- h34 is used now: the next claim needs h35, read once by the benchmark thread
- open: a report with book and market value under one merged title (24 proposals of book values), two rows of one product on one line

## Acceptance Criteria

- [x] #1 lots repeated below their holding are in no total, on the same page and on the next one
- [x] #2 of one list at two dates only the later one counts, with a warning on the document
- [x] #3 two different lists at two dates are both counted
- [x] #4 a market value is preferred to a book value beside it
- [x] #5 a text layer without real characters is read as an image

## Outcome

Whole documents. All sets are used, so this is a regression check and no accuracy claim.

| | Counted right | Counted wrong |
|---|---|---|
| h34 before (362) | 165 | 107 |
| h34 after | 180, and 54 more from the page image, marked for the OCR check | 1 |
| h24 to h33 before (5,475), models that never saw the issuer | 4,972 | 61 |
| h24 to h33 after | 4,980 | 36 |

On h34 69 more holdings are proposed right and 28 wrong (before: 64 and 51). About 220 price lists, fund sheets, KIDs and cost reports:
no holding proposed in any.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.99-counted-twice | 4187b03a | 2027-01-02 | reader, tests, Italian warning |
