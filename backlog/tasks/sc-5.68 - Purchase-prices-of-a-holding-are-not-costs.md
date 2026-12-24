---
id: SC-5.68
title: Purchase prices of a holding are not costs
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.68-cost-basis"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/222"
created_date: "2026-12-24 19:00"
updated_date: "2026-12-24 20:13"
labels:
  - extraction
dependencies:
  - SC-5.64
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/verify.py
  - backend/src/pce/extraction/vocab.py
  - backend/tests/test_finder_statement_columns.py
  - backend/tests/test_verify_unnamed_costs.py
  - frontend/tests/e2e/feelens.spec.ts
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: "cost basis", "book cost" and unit prices of holdings are no longer read as the name of a cost.

## Description

### Context
On the fresh set h16 (23 pages, 12 documents, 164 fees) only 109 of 245 accepted figures were fees. Two tables gave 109
of the 136 wrong ones: an income table with the column "AMIT cost base" and a list of holdings with "UNREALIZED COST
BASIS" and "PRICE". The word "cost" in "cost basis" was taken as the name of a cost.

### User Flow Impact
The analyst sees far fewer figures that are no fee on client statements.

### Performance / Efficiency Impact
None.

### Proposed Approach
One expression, `vocab.NO_PURCHASE`, says which "cost" is what was paid for a holding (English, French, Italian,
Spanish). The finder and the review of client reports both use it. A page that prints unrealised gains, a cost basis or
quantities counts as a client report in that review. "T. Rowe Price" is a company, not a price. An entry whose own words
name the fee and print an amount too ("Periodic Fee: Quarterly $250.00 (04/01 to") names the fee of the amount beside it.

### Risks & Follow-ups
The rules were written on h16 and need a fresh set. Open: a zero gain beside a fee entry is still offered as a fee; the
second reader reads "$" as a digit, which sends right figures to review (own story).

## Acceptance Criteria

- [x] #1 a table with a cost base or cost basis column gives no accepted fee
- [x] #2 "average costs", "tax costs", "costo totale" and "coûts récurrents" stay costs
- [x] #3 an entry that prints an amount in its own words still names the fee
- [x] #4 no practice page loses a fee

## Implementation Notes

None.

## Outcome

- **Status**: completed

h16 (used up, not a fresh result): 129 of 164 fees found before and after; accepted figures that are right 109 of 245 ->
109 of 133. h11 to h15 and s1: no fee lost, no right figure lost to this change. 502 practice and regression pages:
14,410 of 14,697 found before and after, no page worse, four wrong figures fewer accepted.

## Issues Encountered

The GitHub check failed once in `feelens.spec.ts` 03: the test counted the highlighted boxes before the page had drawn
them, when only the box of the small crop was there. It now waits for the boxes; the expected number is unchanged.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.68-cost-basis | acd4a5d | 2026-12-24 | purchase prices are not costs |
| claude/sc-5.68-cost-basis | a404343 | 2026-12-24 | no crash on a unit cell |
