---
id: SC-5.97
title: Lists with book and market value, proven by their security numbers
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.97-two-values"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/343"
created_date: "2027-01-02 08:18"
updated_date: "2027-01-02 08:18"
labels:
  - extraction
dependencies: [SC-5.96]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_coded_lists_and_total_names.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a list that prints a security number on its rows and a column titled market value needs no price to be believed.

## Description

### Context
On the blind set h32 the app found 213 of 521 holdings alone and 437 once a person confirmed the columns it proposed. Most of the gap are
lists with book and market value side by side and no price, so nothing multiplies out. Two causes:
- a US city report prints a CUSIP on each row, but only ISINs counted as proof
- an Italian list of 50 shares did not add up to its total, because "TOTALENERGIES SE" was taken for a total

### User Flow Impact
- Rows with a CUSIP and one clear amount under a title that says value are holdings, when most codes of the list have a right check
  digit. A scan may have misread some. Lists of payments and purchases are left out.
- TotalEnergies, Total SA and Total Capital are companies.
- Two equal lots on two pages of one proven list both count. Before, the second one was dropped as a repetition.
- "Partecipazioni", "Fondi" and the like, alone in a row, are asset classes.

### Performance / Efficiency Impact
None measurable.

### Proposed Approach
- `columns._coded_rows` (was `_isin_rows`), `columns._cusips` finds the column of codes
- `holdings._SUM`, `columns._NO_HOLDING`

### Risks & Follow-ups
- the printed total shown for the city report is that of the face value, so the check says the sum differs
- a list of 14 shares and a sheet with names only and no amounts per name (39 holdings) stay for a person
- h32 is used now: the next claim is h33, read once by the benchmark thread

## Acceptance Criteria

- [x] #1 a list with CUSIPs and no price is read without a person
- [x] #2 TotalEnergies is a holding and does not close a list
- [x] #3 sums, purchases and asset classes give no holding
- [x] #4 older documents lose no holding

## Outcome

Whole documents, table model off after, on before. h32 is used: a regression check, no claim.

| | Before (blind) | After |
|---|---|---|
| h32 | 213 of 521, 14 wrong | 450 of 521, 5 wrong |
| US city report | 13 of 177 | 175 of 177 |
| Italian foundations | 49 of 111 and 25 of 68 | 99 of 111 and 50 of 68 |
| h31, h30, h29, h28, h27 | 479, 765, 457, 499, 804 | the same |
| closed documents (held_out) | 66 of 81, 5 wrong | the same |
| 2,665 older pages | 3,050 holdings | 3,052, the two new ones are TotalEnergies |

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.97-two-values | 369677f6 | 2027-01-02 | reader, tests |
