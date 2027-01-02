---
id: SC-5.96
title: The decimal mark of a page comes from its large amounts, else from the document
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.96-decimal-mark"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/341"
created_date: "2027-01-02 07:39"
updated_date: "2027-01-02 07:39"
labels:
  - extraction
dependencies: [SC-5.95]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/columnmodel.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/totals.py
  - backend/tests/test_decimal_mark_of_document.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: "500.000" is half a million on an Italian page, also when the bond names on it say "4.85".

## Description

### Context
On the blind set h31 the app found 230 of 508 holdings. 252 of the missed ones stand in one Italian list of bonds. Its amounts have no
decimals ("1.098.170"), and coupons inside the bond names ("BTPS 2.45") voted for the point, so the app could not tell whether "500.000"
is 500 or 500,000 and left the rows out. In a city report 43 balances by fund were read as holdings.

### User Flow Impact
- Amounts with thousands ("1.098.170", "1,098.17") decide the decimal mark of a page before short figures do.
- A page that does not show its mark is read with the mark of the document.
- What stands under "Cash balances by fund" or "by financial institution" is no holding.

### Performance / Efficiency Impact
None measurable: 9 seconds for the 9 pages of the Italian list as before.

### Proposed Approach
- `holdings._decimal_mark` counts large amounts apart, `PageInfo.mark` carries the mark of the document
- `columns._balances_from`

### Risks & Follow-ups
- a document that mixes two notations in its large amounts keeps both readings, as before
- a performance report with names around their figures (14 holdings) is still a gap
- h31 is used now: the next claim is h32, read once by the benchmark thread

## Acceptance Criteria

- [x] #1 the Italian list is read without a person
- [x] #2 balances by fund give no holding
- [x] #3 older statements lose no holding

## Outcome

Whole documents, table model off after, on before. h31 is used: a regression check, no claim.

| | Before (blind) | After |
|---|---|---|
| h31 | 230 of 508, 71 wrong | 479 of 508 |
| Italian list of bonds | 96 of 348, 25 wrong | 342 of 348, 0 wrong |
| city report | 47 of 50, 45 wrong | 50 of 50, 2 wrong |
| h30, h29, h28, h27 | 765, 457, 499, 804 | the same |
| closed documents (held_out) | 66 of 81, 5 wrong | the same |
| 2,665 older pages | 3,051 holdings | 3,050: one row less in a fund report, which the app does not show |

An older Italian document gives 40 instead of 19 holdings once its columns are confirmed.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.96-decimal-mark | 91c5ab12 | 2027-01-02 | reader, tests |
