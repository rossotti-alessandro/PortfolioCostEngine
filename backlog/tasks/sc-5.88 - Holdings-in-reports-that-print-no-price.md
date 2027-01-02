---
id: SC-5.88
title: Holdings in reports that print no price, with the right value column
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.88-market-value-columns"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/317"
created_date: "2027-01-02 01:20"
updated_date: "2027-01-02 01:11"
labels:
  - extraction
dependencies: [SC-5.86]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columnmodel.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/data/columns.pkl
  - backend/src/pce/evaluation/train_columns.py
  - backend/tests/test_column_model.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: reads tables that print a name and a value but no price, and no longer shows a group or a total as a holding.

## Description

### Context
The blind set h24 (ten yearly reports never seen before) gave 137 of 518 holdings without a person, 13 wrong. After
confirming the proposed columns it gave 355, with 134 wrong, 27 of them not waiting in review. Its tables print no
price, so quantity times price proves nothing, and often print cost, last year and this year side by side.

### User Flow Impact
- Rows with a valid ISIN and one clear amount under a title that says value count without a person.
- After the analyst confirms the columns, every row without its own proof waits for review.
- Country and group subtotals, "brought forward" lines and a year in a sentence are no longer holdings.

### Performance / Efficiency Impact
No measurable change. The model file grows from 3.7 to 4.1 MB.

### Proposed Approach
- among value columns of the same table, prefer the market value of the latest year over cost, book value and older years
- a row printed over its members and equal to their sum is their group
- a name that goes on in the line below keeps its second half
- the model is trained again with h24

### Risks & Follow-ups
- h24 is used now: the next accuracy claim needs a new set
- lists without an ISIN, a quantity or a price still wait for the analyst

## Acceptance Criteria

- [x] #1 no wrong row of h24 is shown without review
- [x] #2 older whole documents lose no holding
- [x] #3 each rule has a synthetic test

## Outcome

Each page read with a model that never saw its issuer. These sets are all used: a regression check, not an accuracy claim.
"Confirmed" means the proposed columns accepted unchanged; its wrong rows wait in review unless stated.

| Set | Without a person, before | after | Confirmed, after |
|---|---|---|---|
| h20 | 73 of 86, 1 wrong | the same | 73, 9 wrong, 2 not in review |
| h21 | 101 of 108, 2 wrong | the same | 102, 20 wrong, 2 not in review |
| h22 | 72 of 101, 0 wrong | 74, 1 wrong | 98, 22 wrong, 1 not in review |
| h23 | 206 of 316, 1 wrong | 207, 1 wrong | 255, 5 wrong, 1 not in review |
| h24 | 137 of 518, 13 wrong | 185, 0 wrong | 498, 26 wrong, all in review |

"Before" is the reader without the learned model. The seven closed documents, run once, totals only: 66 of 81, 5 wrong, as before.

On 2,665 pages of older whole documents the 15 rows that disappear are all asset classes or group subtotals. 48 are
added, nearly all real; a few are bank deposits, share movements or a custodian's name in fund reports, from which the app shows no holdings.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.88-market-value-columns | 280f4511 | 2027-01-02 | Reader, model and tests |
