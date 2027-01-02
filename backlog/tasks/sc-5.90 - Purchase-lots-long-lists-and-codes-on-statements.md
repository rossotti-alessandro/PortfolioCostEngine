---
id: SC-5.90
title: A product's total instead of its purchase lots, long lists proven by their total, codes, faster reading
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.90-lots"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/325"
created_date: "2027-01-02 02:40"
updated_date: "2027-01-02 03:16"
labels:
  - extraction
dependencies: [SC-5.89]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/lots.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/ruled.py
  - backend/tests/test_purchase_lots.py
  - backend/tests/test_ruled.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: stops purchase lots from passing for holdings, reads long lists that print no price, and opens each page once.

## Description

### Context
The blind set h26 (seven new documents) gave 138 of 383 holdings without a person and 46 wrong ones, none of them in review.
Most wrong rows were purchase lots of two American statements, shown with their cost as value. Two long lists without a price
gave nothing, although they add up to their printed total.

### User Flow Impact
- Lots that add up to a "Total" row are one holding, also over a page break. Its name and code come from the lines above the lots.
- A list of 15 rows or more that adds up to its printed total is read without a click, over one or more pages.
- The code (CUSIP) under a name is read, and a name over several lines is read up to its code.
- The code of a product no longer comes from the product below it.
- A bond listed a second time without its price counts once.
- A holding on a statement that prints no currency stays without one, for a person to pick. It was given CHF before.

### Performance / Efficiency Impact
Ruled tables are found while the page is open for its text. Each page was opened and parsed twice before. Schwab statement
(38 pages, table model off, same machine): 42.7 s to 26.7 s. Documents with few drawings gain little.

### Proposed Approach
- `lots.whole` gives the same pages with each group of lots as one row, only where two columns add up
- `columns.listed` proves long lists by their total
- evidence still points at the printed rows

### Risks & Follow-ups
- h26 is used now: the next accuracy claim needs h27, which is closed
- a list without a price and without a total (West of Scotland) still needs one click
- training the column model with h26 gave no gain and cost 3 holdings on the closed documents, so the model stays as it was

## Acceptance Criteria

- [x] #1 no purchase lot of h26 is shown as a holding
- [x] #2 older whole documents lose no holding
- [x] #3 fees on price lists and cost sheets stay the same
- [x] #4 each rule has a synthetic test

## Outcome

Whole h26 documents, table model off, column model that never saw them. The set is used: a regression check, no claim.

| Document | Before (blind) | After |
|---|---|---|
| Schwab | 107 of 109, 0 wrong | the same, 103 of 107 codes right (before: none) |
| Pershing | 19 of 24, 5 wrong | 24, 0 wrong |
| Comerica | 12 of 16, 2 wrong | 14, 0 wrong |
| Wells Fargo | 0 of 15, 39 wrong | 14, 1 wrong (cash listed a second time) |
| Kingswood | 0 of 51 | 51, 0 wrong |
| SOAS | 0 of 102 | 102, 0 wrong |
| West of Scotland | 0 of 66 | 0, all 64 readable rows after one click |
| All | 138 of 383, 46 wrong | 312 of 383, 1 wrong |

h20 to h25 page by page: unchanged. 2,665 pages of older whole documents: no holding lost, 15 added on one German statement whose
list adds up to its total. 11 price lists and cost sheets: the same facts. The seven closed documents, totals only: 66 of 81, 5 wrong,
as before. They were run with the version before, with this one, and with the retrained model, which was dropped (63 of 81).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.90-lots | 1340e3c1 | 2027-01-02 | Reader and tests |
