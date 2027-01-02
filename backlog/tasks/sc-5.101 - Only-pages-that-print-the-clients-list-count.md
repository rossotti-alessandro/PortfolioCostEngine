---
id: SC-5.101
title: Only pages that print the client's list count without a question
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.101-pages-that-hold"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/351"
created_date: "2027-01-02 16:30"
updated_date: "2027-01-02 15:30"
labels:
  - extraction
dependencies: [SC-5.100]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/evaluation/train_rows.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/data/rows.pkl
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/proposals.py
  - backend/tests/test_page_of_holdings.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: a small local model judges the whole page, so a budget or a list of funds' balances no longer counts as holdings.

## Description

### Context
On the last three blind sets (h34 to h36) most wrong holdings were rows of another table: trades, donations, a budget, balances by fund.
Each round added a rule for the document in hand, and the next documents brought another table.

### User Flow Impact
- Rows on a page that hardly prints a client's list wait for a person and are in no total. None is lost.
- Rows with a security number, or with a quantity and a price, do not wait for this reason.
- Trades not settled yet and open derivatives (a "Counterparty" column) are not holdings, also when they go on over the page.
- A long list with one amount on each line is read when it adds up to its printed total.

### Performance / Efficiency Impact
One more small prediction per page with holdings. The model file grows from 0.4 to 0.9 MB. No new dependency, no outside call.

### Proposed Approach
- `proposals.holds_list`, trained by `pce.evaluation.train_rows` on the words of 1,259 public pages; `columns.moves_go_on`,
  `columns._names_and_amounts`

### Risks & Follow-ups
- of 441 labelled pages with holdings the model doubts 31 when it never saw the issuer; their rows wait instead of counting
- h36 is used now: the next claim needs h37, read once by the benchmark thread
- open: pages turned on their side without a usable text layer, names above and below the row of figures

## Acceptance Criteria

- [x] #1 rows on a page of something else wait for a person, also when they add up to a total
- [x] #2 rows with a security number, or quantity and price, are not held back
- [x] #3 unsettled trades are not holdings, also on the next page
- [x] #4 a long list with one amount per line is read when it adds up

## Outcome

The page model trained only on sets older than the one tested, on what the blind runs of h34, h35 and h36 had counted without quantity
and price: 94 of 285 wrong rows wait, and 10 of 304 right ones.

All 104 labelled documents, 6,666 holdings, each with models that never saw its issuer. These sets are used, so no accuracy claim.

| | Before | After |
|---|---|---|
| Wrong, counted without a question | 156 | 45 |
| Right, counted without a question | 5,183 | 5,166 |
| Right, waiting for a person | 885 | 1,003 |
| Wrong, waiting for a person | 232 | 251 |

About 95 price lists, fund sheets, KIDs and cost reports: nothing proposed.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.101-pages-that-hold | 761e6129 | 2027-01-02 | page model, reader, tests |
