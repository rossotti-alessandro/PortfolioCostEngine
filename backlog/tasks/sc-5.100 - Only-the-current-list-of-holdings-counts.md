---
id: SC-5.100
title: Only the current list of holdings counts, under full product names
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.100-current-list"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/349"
created_date: "2027-01-02 14:05"
updated_date: "2027-01-02 13:06"
labels:
  - extraction
dependencies: [SC-5.99]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/layout.py
  - backend/src/pce/extraction/lots.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_current_list.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: lists of earlier quarters, trades and donations no longer add to what the client holds.

## Description

### Context
The blind set h35 (8 documents, 391 holdings, read once) gave 167 holdings counted right and 197 counted wrong; SC-5.99 changed nothing
on it. Most wrong ones were earlier quarters of the same portfolio, an activity page, a list of trades, last year's column and lots
named after their kind. One more document without holdings could not be read at all because of a damaged note.

### User Flow Impact
- Of several quarters in one document only the latest one counts, and the document says so. The others are not proposed either.
- A page that only repeats holdings of other pages, such as the ten largest, adds nothing.
- Lists of trades and of donations are not holdings.
- Beside last year's value, this year's is taken.
- Lots printed as "Client investment", "Total reinvested" and "Total quantity" become one holding with its whole name.
- A damaged note no longer stops the reading of a PDF.

### Performance / Efficiency Impact
None measurable.

### Proposed Approach
- `parsers._listed_at`, `parsers._without_repeats`, `columns._latest_value`, `columns.moves_from`, `lots._without_kinds`

### Risks & Follow-ups
- a page of five or more rows without quantities counts as a repeat only when four in five values are on other pages with a quantity
- h35 is used now: the next claim needs h36, read once by the benchmark thread
- open: investments whose value stands on a total line below their purchases; opening and closing holding in one row

## Acceptance Criteria

- [x] #1 lists of earlier quarters are neither counted nor proposed
- [x] #2 trades and donations are not holdings
- [x] #3 the column of the later year is the value
- [x] #4 lots under a name are one holding with the whole name
- [x] #5 a damaged note does not stop the reading

## Outcome

Whole documents. All sets are used, so this is a regression check and no accuracy claim.

| | Counted right | Counted wrong |
|---|---|---|
| h35 before (391) | 167 | 197 |
| h35 after | 218 | 12 |
| h24 to h33 before and after (5,475), models that never saw the issuer | 4,980 | 36 |
| h34 before and after (362), 54 more right ones wait for the OCR check | 180 | 1 |

On h35 84 more holdings are proposed right and 22 wrong (before: 38 and 4).

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.100-current-list | 3279f76d | 2027-01-02 | reader and tests |
