---
id: SC-5.73
title: Read the decimal mark of the page and prove holdings by their share of the total
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.73-decimal-mark"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/273"
created_date: "2026-12-24 23:05"
updated_date: "2026-12-24 23:14"
labels:
  - extraction
dependencies: [SC-5.72]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/holdings.py
  - backend/tests/test_holdings_reader.py
  - docs/research/GOLD_SET.md
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: "1.352" shares at "169,050" is 1352 at 169.05, never 1.352 at 169050; and a holding priced in another currency is proven by its printed share of the total.

## Description

### Context
On the fund reports of h19 the reader (SC-5.72) showed a wrong price on 31 of 78 holdings, and a wrong quantity on 20 of
them. The value was right: quantity times price gives the same value with either reading of the separators. Nothing
flagged it.

### User Flow Impact
Quantity and price of German and Italian documents are right, or empty when the page does not say which mark is the
decimal one. Holdings priced in a foreign currency appear.

### Performance / Efficiency Impact
None.

### Proposed Approach
Numbers that leave no doubt ("783.469,95") name the decimal mark of the page. Without them, two readings that both fit
leave quantity and price empty. A face value "in 1.000" is multiplied out. A value also counts as proven when at least
four rows are the printed percentages of one same total.

### Risks & Follow-ups
- More holdings enter the portfolio value.
- Not read: the snapshot layout with "Total 35 holdings" as its title of names (h19 simmons).

## Acceptance Criteria

- [x] #1 no wrong quantity or price on the pages of h18, h19 and the practice part
- [x] #2 a page without a decimal mark leaves quantity and price empty
- [x] #3 groups of holdings and cost tables with percentages are no holdings
- [x] #4 no fee figure is lost on the 502 practice pages

## Implementation Notes

None.

## Outcome

- **Status**: completed

Not fresh numbers, h19 was used to write this: client reports 46 -> 49 of 87, fund reports 78 -> 213 of 218. Quantities,
prices and currencies given but wrong: 0 on h18, h19 and the practice part. h18 stays at 50 of 78, practice at 85 of 86.
Fees on the 502 practice pages and on h11 to h16 and s1 are unchanged. The next claim needs a new set.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.73-decimal-mark | 50dbefa | 2026-12-24 | decimal mark of the page, share proof, tests |
