---
id: SC-5.60
title: Read percent fees printed without a sign
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.60-rates-without-sign"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/198"
created_date: "2026-12-24 07:30"
updated_date: "2026-12-24 05:40"
labels:
  - extraction
dependencies:
  - SC-5.59
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/numbers.py
  - backend/src/pce/extraction/grid.py
  - backend/src/pce/extraction/tablemodel.py
  - backend/src/pce/evaluation/metrics.py
  - backend/tests/test_finder_yearly_rates.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: "0.73" under "Annual Management Charge" is read as 0.73 %, and "0.45 per mille" as 0.045 %.

## Description

### Context
The fresh test set h12 (34 public pages, 20 documents, 873 fees) was run once on the frozen version of SC-5.59 and on
main: 683 fees found by both (78.2%). 168 of the 190 misses are on two pages of one insurance charges sheet that never
prints a percent sign, so every rate was reported as an amount of money. A price list's "0,45 ‰" was an amount too.

### User Flow Impact
A yearly charge is shown as a percentage, not as a sum of money. A rate in per mille or basis points is shown in percent;
the printed form stays in the evidence.

### Performance / Efficiency Impact
None.

### Proposed Approach
Ongoing charge, AMC, OCF, TER, MER and Gesamtkostenquote are percentages by definition. A column of at least three small
figures without unit becomes a rate when the charge heads the column, or titles a table that holds only such figures.
A currency in the header keeps the amounts. The scorer compares per mille and basis points in percent as well.

### Risks & Follow-ups
The h12 set is used up: a new fresh set must confirm the gain. Several bands of one price list page (Freiburg) still get
the wrong heading.

## Acceptance Criteria

- [x] #1 a column headed by a yearly charge without a sign gives rates, one with a currency gives amounts
- [x] #2 per mille and basis points are stated in percent
- [x] #3 no practice page loses a fee

## Implementation Notes

Stacked on SC-5.59.

## Outcome

- **Status**: completed

502 practice and regression pages: 14,404 -> 14,409 of 14,697 found, no page worse, wrong figures marked sure 21 -> 21.
The first copy of h12 (45 pages, now used for tuning, not a fresh result): 794 -> 999 of 1,019 found, accepted figures
right 716 of 1,015 (70.5%) -> 920 of 1,004 (91.6%).

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.60-rates-without-sign | ba600e0 | 2026-12-24 | yearly charges without a sign, per mille |
