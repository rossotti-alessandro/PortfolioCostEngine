---
id: SC-5.64
title: Keep lots, account values and dates out of the fees
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.64-statement-holdings"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/211"
created_date: "2026-12-24 18:30"
updated_date: "2026-12-24 18:05"
labels:
  - extraction
dependencies:
  - SC-5.63
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/numbers.py
  - backend/tests/test_finder_statement_columns.py
  - backend/tests/test_number_pairs.py
  - backend/src/pce/extraction/verify.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_verify_unnamed_costs.py
  - frontend/src/lib/trail.ts
  - frontend/src/lib/it.ts
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: purchase lots, portfolio values and dates of a client statement are no longer offered as fees.

## Description

### Context
On h15, 22 new pages, SC-5.63 cut the wrongly accepted figures from 187 to 111, but on client statements only 77 of 163
accepted figures were fees. The practice set s1 (22 other statement pages, 184 fees) shows what still gets through:
the lots of a holding ("Cost per share | Cost Basis | Gain/Loss"), the portfolio value beside a fee column, growth
rates, and dates read as one number ("31 2016" as 31 201).

### User Flow Impact
The analyst sees fewer figures that are no fee.

### Performance / Efficiency Impact
None.

### Proposed Approach
Extend the column rules of SC-5.63: a table titled by cost basis, book cost or gain and loss is one of holdings;
portfolio value, average daily balance and investment amount are worth. A column whose title also names charges keeps its
figures. A two-part line inside a holdings table is a new header only when both parts are titles. A grouped number may
not end in front of another digit.

On a page of the client's own report (two of: its worth, its performance, "your account", a list of holdings), a figure
whose row, column and section name no cost goes to review with the reason "no cost is named next to it". Price lists
name services without a cost word and are left alone.

### Risks & Follow-ups
The rules were written on s1 and need a fresh set. Open: contributions and grants of an education savings plan, tax on
fees (the gold does not count it), text that the PDF prints with broken letter codes.

## Acceptance Criteria

- [x] #1 the lots of a holding give no fee
- [x] #2 the portfolio value beside a fee column gives no fee, the fee column stays
- [x] #3 a day and its year are not one number
- [x] #4 no practice page loses a fee
- [x] #5 a ratio or weight on a client report is never accepted as a fee

## Implementation Notes

None.

## Outcome

- **Status**: completed

s1 (practice, not a fresh result): 181 of 184 fees found before and after; accepted figures that are right 177 of 265 ->
177 of 216. h11 to h14 and the 502 practice and regression pages (14,409 of 14,697 found): no fee lost, no page worse. The review rule was written on h15 (then used up): accepted
figures that are right 145 of 252 -> 145 of 198; over h11 to h14, s1 and the 502 pages it sends three right figures to
review at most.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.64-statement-holdings | 77c98de | 2026-12-24 | lots, account values and dates |
| claude/sc-5.64-statement-holdings | 639310c | 2026-12-24 | review figures that name no cost |
