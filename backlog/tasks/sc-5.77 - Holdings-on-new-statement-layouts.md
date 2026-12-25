---
id: SC-5.77
title: Read the holdings that new client statements showed as missing
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.77-new-statement-layouts"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/287"
created_date: "2026-12-25 02:00"
updated_date: "2026-12-25 01:03"
labels:
  - extraction
dependencies: [SC-5.74, SC-5.75]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_holdings_reader.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: fix the causes of the holdings missed on the fresh h21 statements.

## Description

### Context
The reader frozen at eb54923 found 62 of 105 holdings page by page on the fresh set h21, and 38 of 105 when the
documents were read whole, as an upload is.

### User Flow Impact
More holdings read, so portfolio totals change on the layouts below.

### Performance / Efficiency Impact
None measured.

### Proposed Approach
- Text tilted by a rounding error was read letter by letter.
- A long report with fee words in it was taken for a price list. With three or more proven holdings it is a statement;
  a fund's own report stays what it is.
- Bonds priced per 100 beside a purchase value: the reading whose values add up to a printed total stands.
- "105,72 US" is a dollar price; a currency may stand after its figure; an ISIN may stand above the name.
- Titles broken by a hyphen, a cash balance beside the titles, more German and French titles.

### Risks & Follow-ups
The figures below come from the set the rules were written on. A new claim needs a new set (h22).

## Acceptance Criteria

- [x] #1 each cause has a SYNTHETIC test that fails without the change
- [x] #2 no fee figure changes on the earlier public pages
- [x] #3 no real price list becomes a statement

## Implementation Notes

A row still counts only when the page's own figures prove it.

## Outcome

- **Status**: completed

h21, NOT fresh any more: single pages 62 -> 100 of 105, whole documents 38 -> 99 of 105, wrong 9 -> 3, no wrong
currency. Earlier sets: no holding lost. Fees: 502 practice pages and h11 to h16 unchanged. 0 of 23 public price lists
become statements.

## Issues Encountered

Still missed: a misprinted price, two cash lines, two dollar funds whose euro value stands in another column.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.77-new-statement-layouts | c3c9c39 | 2026-12-25 | reader fixes, tests |
