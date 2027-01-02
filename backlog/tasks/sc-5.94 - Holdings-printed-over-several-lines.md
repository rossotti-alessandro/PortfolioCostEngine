---
id: SC-5.94
title: Holdings printed over several lines, and the market value beside the cost
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.94-holdings-over-lines"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/335"
created_date: "2027-01-02 05:36"
updated_date: "2027-01-02 05:36"
labels:
  - extraction
dependencies: [SC-5.93]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/blocks.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/totals.py
  - backend/tests/test_holdings_over_lines.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a holding printed over two to five lines is read as one, whatever the bank puts on each line.

## Description

### Context
The blind set h29 (seven new documents) gave 144 of 458 holdings, the same as the version before SC-5.93. Three causes cover most of
the 314 missed: one holding takes several lines, cost or book value stands beside the market value, and lists of payments to come
were taken for holdings.

### User Flow Impact
- Lines that belong to one holding are found by the white space between holdings. Figures above each other become two columns, with
  their titles. The page is used only when it proves clearly more holdings than the page as printed.
- The value comes from the one column titled market or fair value. Two such columns decide nothing.
- Lists with a transaction type, a payment date or a trade date and no value title give no holdings.
- The printed total is also found on "Total / Average" lines, and under a list without a word when the holdings add up to it.

### Performance / Efficiency Impact
A page with holdings over several lines is read twice. 2,665 older pages take 53 seconds on 4 processes.

### Proposed Approach
- `blocks.joined` gives the page to read and the page as printed, which stays the evidence
- `columns._market_value` and `columns._moves_from`, `totals.find`

### Risks & Follow-ups
- h29 is used now: the next claim is h30, read once by the benchmark thread
- the sum of a list without a word counts only when it agrees, so it never raises a warning

## Acceptance Criteria

- [x] #1 holdings over two to five lines are read without a rule for one bank
- [x] #2 older whole documents lose no holding
- [x] #3 synthetic tests for each rule

## Outcome

Whole h29 documents, table model off. The set is used: a regression check, no claim.

| | Before (blind) | After |
|---|---|---|
| h29 | 144 of 458, 14 wrong | 457 of 458, 0 wrong |
| h28 | 499 of 501 | 499 of 501 |
| h27 | 804 of 808 | 804 of 808 |
| 2,665 older pages | 3,051 holdings | the same 3,051 |
| closed documents (held_out) | 66 of 81, 5 wrong of 71 read | 63 of 81, 2 wrong of 65 read |

The closed documents lose three right and three wrong holdings. They stay closed, so the cause is not known.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.94-holdings-over-lines | 1d32ea68 | 2027-01-02 | reader, tests |
