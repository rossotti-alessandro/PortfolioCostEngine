---
id: SC-5.95
title: Tables printed sideways, value over price in one column, kinds of holdings
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.95-totals-beside-codes"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/338"
created_date: "2027-01-02 06:48"
updated_date: "2027-01-02 06:49"
labels:
  - extraction
dependencies: [SC-5.94]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/turned.py
  - backend/src/pce/extraction/blocks.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_sideways_tables_and_totals.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a wide table printed sideways on an upright page is read like any other, and a summary by asset class is no holding.

## Description

### Context
The blind set h30 (six new documents) gave 339 of 861 holdings with 14 wrong, against 355 before SC-5.94. SC-5.94 lost 135 bonds on one
document: with the code column recognised, the line "Security Type Sub-Total" stood in the name column and no longer counted as a total.
All 14 wrong rows are summaries by security type. An Italian document prints its tables sideways, so the app saw empty pages.

### User Flow Impact
- Pages whose text runs up or down the page are read from a copy in which they are turned. The evidence box points at the page as shown.
- A line of figures alone under a holding ("121,916" over "286.86") belongs to it, also without white space between holdings.
- A line that ends with "Sub-Total" closes a list. Rows under a title like "Security Type" are no holdings.
- The market value column is taken only when the figures do not prove fewer holdings with it.

### Performance / Efficiency Impact
Looking for sideways pages takes 0.25 seconds per document on 86 documents, 0.02 to 0.13 on the six of h30.

### Proposed Approach
- `turned.upright` and `turned.restore` around the whole of `parsers.extract`, so no other step knows about it
- `blocks._pairs`, `holdings.KINDS`, `columns._ENDS_TOTAL`

### Risks & Follow-ups
- naming the columns by hand does not work on a sideways page yet: that screen shows the page as printed
- titles with spaced letters ("P M K T") are not read: 27 holdings of the Italian document
- h30 is used now: the next claim is h31, read once by the benchmark thread

## Acceptance Criteria

- [x] #1 the bonds lost by SC-5.94 are back
- [x] #2 summaries by security type give no holding
- [x] #3 sideways tables are read and their evidence lies on the original page
- [x] #4 older documents lose no holding

## Outcome

Whole h30 documents, table model off. The set is used: a regression check, no claim.

| | Before (blind) | After |
|---|---|---|
| h30 | 339 of 861, 14 wrong | 765 of 861, 0 wrong |
| h29 | 457 of 458 | 457 of 458 |
| h28 | 499 of 501 | 499 of 501 |
| h27 | 804 of 808 | 804 of 808 |
| 2,665 older pages | 3,051 holdings | the same 3,051 |
| closed documents (held_out) | 63 of 81, 2 wrong | 66 of 81, 5 wrong, as before SC-5.94 |

The closed documents were run five times in this story, totals only, because a first version lost 11 holdings there. They guided two
corrections, so they are a regression check here as well.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.95-totals-beside-codes | 9355f040 | 2027-01-02 | reader, tests |
