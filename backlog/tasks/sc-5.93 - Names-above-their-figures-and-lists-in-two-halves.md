---
id: SC-5.93
title: Names printed above their figures, and lists of names and amounts in two halves
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.93-blocks-and-lists"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/332"
created_date: "2027-01-02 04:57"
updated_date: "2027-01-02 04:57"
labels:
  - extraction
dependencies: [SC-5.92]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/columns.py
  - backend/tests/test_blocks_and_lists.py
  - backend/tests/test_printed_total.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a yield, a maturity or accrued interest is never the name of a holding, and a list in two halves is read when it
> adds up to its printed total.

## Description

### Context
The blind set h28 (five new documents) gave 337 of 501 holdings and 47 wrong ones. All 47 were on a UBS statement: the amounts were
right, the names were lines such as "EAI: $623 Current yield: 3.26%". A list of 115 holdings of another document was not read at all.

### User Flow Impact
- When the figures of a holding stand on its last line, its name is the first lines of the block, up to the code.
- Two lists of names and amounts beside each other are read as one when they add up to a printed total, also over two pages and
  without titles. What is printed under both halves follows both.
- After such a list, a shorter one that adds up to its own total is read too. Repeated groups ("Corporate Bonds") are not.
- A printed total smaller than what was read closes one part only, so the total of the account is used for the check.

### Performance / Efficiency Impact
None measured.

### Proposed Approach
- `holdings._over` reads the block above the figures, `columns._two_lists` recognises the halves
- `columns.listed` keeps proven rows, so that a grand total can prove the short groups between the long ones

### Risks & Follow-ups
- h28 is used now: the next claim is h29, read once by the benchmark thread
- two cash lines of the UBS statement are not read; the printed total shows that something is missing

## Acceptance Criteria

- [x] #1 no name on h28 is a yield, a date or accrued interest
- [x] #2 older whole documents lose no holding
- [x] #3 synthetic tests for each rule

## Outcome

Whole h28 documents, table model off. The set is used: a regression check, no claim.

| Document | Before (blind) | After |
|---|---|---|
| UBS | 11 of 60, 47 wrong | 58, 0 wrong |
| Edinburgh | 0 of 115 | 115, 0 wrong |
| Mono County, Brewin, Vanguard | 326 of 326 | the same |

h27: 103 instead of 95 of 106 on one document, the others the same. h20 to h26 the same. Closed documents (held_out): 66 of 81, 5 wrong,
as before. 2,665 older pages: the same 3,051 holdings.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.93-blocks-and-lists | beb6a359 | 2027-01-02 | reader, tests |
