---
id: SC-5.105
title: Units of a table, trades and market values are read by general rules
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.105-units-trades"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/357"
created_date: "2027-01-02 20:00"
updated_date: "2027-01-02 18:52"
labels:
  - extraction
dependencies: [SC-5.104]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/columns.py
  - backend/src/pce/extraction/holdings.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/units.py
  - backend/tests/test_units_and_trades.py
spec_ref: docs/research/DOCUMENT_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: amounts printed in thousands are multiplied, trades are never holdings, and a list proves itself in two more ways.

## Description

### Context
The blind test h38 (234 of 386 right, 136 wrong) gave the same facts with SC-5.101 and with SC-5.104: the fixes for single layouts
bring nothing on new documents. Its causes are general ones, so the remedies here are rules about tables, not about one layout.

### User Flow Impact
- "Importi in euro migliaia" above a list: its amounts are multiplied by 1,000 and get the currency the line names. The holding keeps
  a note of the unit. A list in full amounts under the unit of a chart stays as printed.
- Rows that say "Purchase" or "Sale" in a cell of their own are trades, whatever the titles are.
- A list proven by the total of its book values shows its market values when these add up to their total too.
- "Energy Total" is the subtotal of a sector and proves the rows above it. A ticker of one letter names a holding.
- Security numbers whose values are the printed shares of one same total count without a title that says value.

### Performance / Efficiency Impact
None measurable. No new dependency.

### Proposed Approach
- `units.py`, applied after every proof; the other rules in `columns.py` and `holdings.py`

### Risks & Follow-ups
- a wrong unit would be wrong by a factor of 1,000: it needs a line of its own right above the list, whole amounts, a middle holding
  below 200,000 and no quantity and price that give the printed value
- the screens do not show the unit yet, only the multiplied amount
- the next unseen set (h39) tells whether these rules transfer

## Acceptance Criteria

- [x] #1 the unit of a list is applied, a chart's unit is not
- [x] #2 trades are no holdings
- [x] #3 market values replace book values only when both totals agree
- [x] #4 sector subtotals and shares of one total prove their rows
- [x] #5 none of the 104 older documents is read worse

## Outcome

Same script on both versions, the one before being main after SC-5.104.

| Known documents, no accuracy claim | Before | After |
|---|---|---|
| h38, 386 holdings: counted right / waiting right | 188 / 96 | 327 / 48 |
| h38 with its documents without holdings: counted wrong / waiting wrong | 78 / 85 | 1 / 33 |
| h37: counted right / wrong | 236 / 15 | 236 / 15 |
| 104 older documents: counted right / wrong | 5,255 / 45 | 5,255 / 45 |

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-5.105-units-trades | 3e575ef2 | 2027-01-02 | rules and tests |
