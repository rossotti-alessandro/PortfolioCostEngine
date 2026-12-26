---
id: SC-5.85
title: The right name and ISIN beside a holding, and tables proven by a total with cash
status: "In Progress"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 80
branch: "claude/sc-5.85-names-and-totals"
pr: ""
created_date: "2026-12-26 13:00"
updated_date: "2026-12-26 13:00"
labels:
  - extraction
dependencies: [SC-5.84]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/tests/test_holdings_reader.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a holding no longer takes the name and ISIN of the product above it.

## Description

### Context
On h23, eight documents never seen before, the app read 110 of 316 holdings and 25 of the 135 it showed were
wrong. In 24 of the 25 the figures were right and the name was not: it was cut after its first line, or it was
the ISIN line of the holding above. A wrong ISIN finds the wrong product costs.

### User Flow Impact
Names and ISINs in the holdings list are those of the row. More tables are read without an analyst.

### Performance / Efficiency Impact
None measurable.

### Proposed Approach
- a name over several lines goes on until the line with the product's code
- figures centred on a name and its code take the name right under them, not the farther one above
- white space between two holdings ends the first one's text
- titles centred over their column: the names stand where most rows begin
- cash counts in the sum that proves a list against its printed total
- "Amount" is the value in a table of quantities without another value, a date or a dividend; the product of
  quantity and price, or the total, still has to prove it

### Risks & Follow-ups
Two tables side by side on one page, tables that are pictures, and lists that print only group totals are still
not read. h23 is a used set from now on: a new accuracy claim needs a new set.

## Acceptance Criteria

- [x] #1 each case has a synthetic test
- [x] #2 no page of the public sample documents loses a holding
- [ ] #3 the closed documents are read once with the frozen reader, totals only

## Implementation Notes

Numbers on h18 to h23 are a regression check, not an accuracy claim.

## Outcome

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
