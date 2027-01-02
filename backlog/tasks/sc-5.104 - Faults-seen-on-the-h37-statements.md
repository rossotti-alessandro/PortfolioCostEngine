---
id: SC-5.104
title: Faults seen on the h37 statements are fixed
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.104-h37-faults"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/355"
created_date: "2027-01-02 20:00"
updated_date: "2027-01-02 17:32"
labels:
  - extraction
dependencies: [SC-5.103]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/proposals.py
  - backend/tests/test_statement_faults_h37.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: lists of trades, interest and endowment funds are not holdings, and three kinds of list the app skipped are read.

## Description

### Context
The blind test h37 (251 of 339 right, 43 wrong, plus 29 wrong on documents without holdings) showed faults that other statements
share. The set is used now, so its figures below are a check and no accuracy claim.

### User Flow Impact
- A monthly report with cost and gain columns is no longer taken for a fund's factsheet, so its holdings show.
- A list with security numbers that goes on over the page is read to its end.
- Figures and dates printed with spaces ("1 , 205 , 092 . 734") are read whole.
- Of two value columns with one title, the fuller one is the value.
- Interest earnings, schedules of purchases and sales, endowment funds rolled forward and conflict-of-interest lists give no holding.

### Performance / Efficiency Impact
None measurable. No new dependency.

### Proposed Approach
- rules in `columns.py`, the spaces in `layout.py`, the factsheet test and the list that goes on in `parsers.py`

### Risks & Follow-ups
- layout rules help mostly the documents they were seen on: the next unseen set (h38) tells
- open: a foundation's balances by trust fund are still counted (14 wrong rows in one document)

## Acceptance Criteria

- [x] #1 spaces inside figures and dates are closed, plain text is untouched
- [x] #2 a report with cost and gain is no factsheet
- [x] #3 a list goes on under the same titles, and not into a list of purchases
- [x] #4 lists of interest, trades and rolled-forward funds are not held

## Outcome

Same script on both versions, the one before being main after SC-5.103.

| Known documents, no accuracy claim | Before | After |
|---|---|---|
| h37, 339 holdings: counted right / waiting right | 198 / 79 | 236 / 94 |
| h37 with its documents without holdings: counted wrong / waiting wrong | 72 / 76 | 15 / 40 |
| 104 older documents: counted right | 5,236 | 5,255 |
| 104 older documents: counted wrong | 45 | 45 |

The blind result of h37 says 251 counted right: its scorer also counts 53 rows that wait for a currency only. The 5,236 is the run
before SC-5.103 plus the 70 rows that SC-5.103 added in two documents. On the older documents only three changed, all for the better.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.104-h37-faults | 018e5f7e | 2027-01-02 | rules |
| claude/sc-5.104-h37-faults | 674c417d | 2027-01-02 | schedules of trades, spaced dates, tests |
