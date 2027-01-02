---
id: SC-5.89
title: Valuations of British managers, the right amount beside the book value, faster statements
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.89-valuations"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/321"
created_date: "2027-01-02 01:45"
updated_date: "2027-01-02 02:11"
labels:
  - extraction
dependencies: [SC-5.88]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columnmodel.py
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/data/columns.pkl
  - backend/src/pce/evaluation/train_columns.py
  - backend/tests/test_column_model.py
  - backend/tests/test_holdings_reader.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: reads the layout that gave nothing on h25, stops a book value from passing for the market value, and skips a slow step.

## Description

### Context
The blind set h25 (six valuations sent to institutional clients) gave 324 of 403 holdings without a person, none wrong.
One report gave none of its 75. On two Italian yearly accounts 17 of 32 rows were wrong and shown without review: the
book value was taken for the market value, and the sector for the name.

### User Flow Impact
- Prices with a quotation code are read: "£24.44XD", "USD495.04 LTP", "SEK338.90 LTPCD".
- "Holding" beside "Security description" is the quantity, and the second line of a name belongs to it.
- "Operazione" as the kind of a holding no longer hides the table from the column model.
- A currency inside a bond's name ("BTP USD") is not the currency of the table.

### Performance / Efficiency Impact
The table model is skipped on a page where at least half of the rows were read as holdings. It names fees only. Real
model, same machine: Sarasin valuation 20.1 s to 2.5 s. Statements whose slow pages are notes or movements gain nothing.

### Proposed Approach
- rules for the printed forms above, each with a synthetic test
- a line of titles that prints only years is no row of the table
- the column model is trained again with h25

### Risks & Follow-ups
- h25 is used now: the next accuracy claim needs h26, which is closed
- a table without any column title (Tortona) still needs a person

## Acceptance Criteria

- [x] #1 no wrong row on the Italian accounts is shown without review
- [x] #2 older whole documents lose no holding
- [x] #3 fees on pages where the table model is skipped stay the same
- [x] #4 each rule has a synthetic test

## Outcome

Each page read with a model that never saw its issuer, page by page. All sets are used: a regression check, no claim.

| Set | Without a person, before | after | Confirmed, after |
|---|---|---|---|
| h20 | 73 of 86, 1 wrong | the same | 73, 9 wrong |
| h21 | 101 of 108, 2 wrong | the same | 102, 20 wrong |
| h22 | 74 of 101, 1 wrong | 74, 0 wrong | 98, 2 wrong |
| h23 | 207 of 316, 1 wrong | the same | 283, 13 wrong |
| h24 | 185 of 518, 0 wrong | the same | 498, 26 wrong |
| h25 | 324 of 403, 0 wrong (blind, whole files) | 394, 1 wrong | 398, about 50 wrong |
| h25_accounts | 15 of 79, 17 wrong (blind, whole files) | 30, 0 wrong | 31 to 50 |

The seven closed documents, run once, totals only: 66 of 81, 5 wrong, as before. On 2,665 pages of older whole documents the
15 rows that disappear are asset classes or group subtotals, as with SC-5.88. No given currency is wrong on h20 to h23.

Fees with the table model kept and skipped, real model: 16 of 16 on the four labelled pages with fees where the step is skipped, and
the same figures on four whole h25 reports.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.89-valuations | 0106c3d8 | 2027-01-02 | Reader, model and tests |
