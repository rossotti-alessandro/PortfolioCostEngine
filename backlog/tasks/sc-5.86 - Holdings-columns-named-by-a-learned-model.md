---
id: SC-5.86
title: Holdings columns named by a learned model, for banks the app has never seen
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.86-learned-columns"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/313"
created_date: "2027-01-02 00:10"
updated_date: "2027-01-02 00:43"
labels:
  - extraction
dependencies: [SC-5.80, SC-5.85]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columnmodel.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/data/columns.pkl
  - backend/src/pce/evaluation/train_columns.py
  - backend/tests/test_column_model.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a small local model says which column of a holdings table is which, whatever the bank calls it.

## Description

### Context
On 28 public documents never seen before, the app read 224 of 611 holdings. With the right columns known it can
read more than nine in ten of the labelled ones, and more lists of titles did not carry over to new banks.

### User Flow Impact
- More holdings are read without a person. A row still counts only when the page's own figures prove it.
- "Show the columns" on the Documents page now opens with the columns already named: the analyst checks them and
  presses once, and the app remembers them for later statements with the same titles.
- More tables are announced as not read.

### Performance / Efficiency Impact
About 11 ms a page. The model file is 3.7 MB.

### Proposed Approach
- a forest of 100 decision trees judges each column by its cells, its place, its title and the arithmetic between
  the columns; the best set of columns is chosen together
- rows are then read by the reader that exists, with plain titles in place of the printed ones
- a row of the model must print a quantity, and the table at least three such products: names and amounts that only
  add up to a total are as often asset classes or the movements of a year
- two equal tables beside each other are read as one
- with confirmed columns, a name may run over several lines

### Risks & Follow-ups
- the model file is a pickle: it loads only when its SHA-256 is the pinned one; `PCE_COLUMN_MODEL=off` disables it
- lists that print only names and amounts stay with the analyst
- the accuracy on new documents is measured by the benchmark thread on h24, once

## Acceptance Criteria

- [x] #1 every page is tested by a model that never saw another page of its issuer
- [x] #2 no page of the public sample documents loses a holding
- [x] #3 each rule has a synthetic test
- [x] #4 an altered model file is refused

## Implementation Notes

Train again with `python -m pce.evaluation.train_columns --others <folder> --write`. The sets are listed by name in
the script; `held_out` and h24 are not among them.

An earlier version also took rows that only add up to the printed total. On the labelled pages it looked better (371
of 611), but on 491 pages of whole statements it took summaries by asset class and yearly movements for holdings.

## Outcome

Model alone, issuers never seen, 52 pages of client reports with 611 holdings (h20 to h23): 341 to 349 counted without
a person (56 to 57%), 2 to 3 wrong; 479 (78%) after confirming the proposed columns unchanged, with 63 wrong rows
waiting in review. This is a test during development, not an accuracy claim.

App as a whole, page by page, table model off (used sets, a regression check):

| Set | Before | After |
|---|---|---|
| h20 | 73 of 86, 2 wrong | 73 of 86, 2 wrong |
| h21 | 101 of 108, 2 wrong | 101 of 108, 2 wrong |
| h22 | 72 of 101, 5 wrong | 93 of 101, 0 wrong |
| h23 | 206 of 316, 1 wrong | 206 of 316, 1 wrong |
| 7 closed documents, totals only, two frozen versions | 63 of 81, 2 wrong | 66 of 81, 5 wrong |

On 2,665 pages of whole documents no holding is lost and 23 are added. Statement pages announced as not read: 11
before, about 31 of 491 after.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.86-learned-columns | 65d09ced | 2027-01-02 | Model, reader and tests |
