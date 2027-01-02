---
id: SC-5.91
title: Prices in another currency, two lists beside each other, totals of funds with reinvestments
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.91-foreign-prices"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/328"
created_date: "2027-01-02 03:58"
updated_date: "2027-01-02 03:59"
labels:
  - extraction
dependencies: [SC-5.90]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/lots.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_foreign_prices_and_lists.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a list's total no longer passes for its last fund, and holdings priced in another currency are proven by the exchange rate the document prints.

## Description

### Context
The blind set h27 (six new documents, whole files) gave 512 of 808 holdings without a person and 5 wrong ones, none of them in
review. One of the five was the printed total of a list, 539.7 million, shown as the value of its last fund.

### User Flow Impact
- Two lists beside each other are read as two, also when their columns are not equally far apart (both must print ISINs). A total
  without a name beside the last row is the total.
- Quantity x price in another currency is accepted when it is the value times an exchange rate printed in the document, or right
  under the price. Before, three rows in the same currency were needed.
- Titles over three lines ("Market Price / Forex Rate / Yield") name the three lines each holding takes.
- A fund with purchases and reinvestments is its "Total" row, not its first purchase.
- The cash at each bank above "BANK DEPOSITS" is read. An overview of accounts gives no holding.

### Performance / Efficiency Impact
None measured: eight price lists and cost sheets take the same time.

### Proposed Approach
- `columns.side_by_side` accepts uneven distances when both halves print a valid ISIN in the same cell
- `holdings.printed_rates` collects the rates of the document, `_by_rate` tests them to the last printed digit
- `lots.whole` knows the subtotal "Purchases" and a first lot beside the name, also over a page break

### Risks & Follow-ups
- h27 is used now: the next accuracy claim needs h28
- the blind comparison shows that layout rules carry over little: SC-5.90 added 27 holdings on h27. A general check, the sum read
  against the printed total, should tell the analyst when a part of a document was not read
- on a line that prints two holdings, the evidence box covers the whole line

## Acceptance Criteria

- [x] #1 no printed total of h27 is shown as a holding
- [x] #2 older whole documents lose no holding
- [x] #3 fees on price lists and cost sheets stay the same
- [x] #4 each rule has a synthetic test

## Outcome

Whole h27 documents, table model off. The set is used: a regression check, no claim.

| Document | Before (blind) | After |
|---|---|---|
| London School of Economics | 157 of 315, 1 wrong | 315, 0 wrong |
| Morgan Stanley | 194 of 206, 4 wrong | 206, 0 wrong |
| Reading 2021 | 36 of 80 | 79, 0 wrong |
| Reading 2017 | 24 of 106 | 95, 0 wrong |
| Washington Trust, Commonwealth | 77 of 77, 24 of 24 | the same |

Older sets h20 to h26: the same holdings and the same wrong ones. Closed documents (held_out, run once): 66 of 81, 5 wrong, as
before. 2,665 older pages: none of 3,049 holdings lost, 2 right ones added. Eight price lists and cost sheets: identical facts.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.91-foreign-prices | ade80707 | 2027-01-02 | reader, tests |
