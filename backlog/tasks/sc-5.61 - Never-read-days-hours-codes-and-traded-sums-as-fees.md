---
id: SC-5.61
title: Never read days, hours, codes and traded sums as fees
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.61-numbers-that-are-no-fee"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/204"
created_date: "2026-12-24 16:10"
updated_date: "2026-12-24 16:32"
labels:
  - extraction
dependencies:
  - SC-5.60
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_finder_never_money.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: "31.03.", "8.30 bis 17.30 Uhr", a phone number or "$0 - $10,000" is no longer offered as a fee.

## Description

### Context
On the used page sets h11, h12 and h13, 260 of 2,214 figures the app accepts are not a fee of the page. Many can be told
from their printed form alone: days of a quarter's end, opening hours, the printer's code of a form, phone numbers, tax
already in a price, the band of sums at the start of a price row, and the growth columns of a cost illustration.

### User Flow Impact
Fewer figures that are not fees reach the list the analyst reads.

### Performance / Efficiency Impact
None.

### Proposed Approach
Refuse a number by its own form and the words directly beside it, before it becomes a fee candidate. Tax printed on top
of a price ("zzgl. 20 % USt") stays.

### Risks & Follow-ups
The rules were written on h11 to h13, so a new fresh set must confirm the gain. Open: card purchases on a statement,
cost illustrations whose column titles are printed over several interleaved lines, letter-spaced statement text.

## Acceptance Criteria

- [x] #1 days, hours, form codes, phone numbers and included tax are not read as fees
- [x] #2 a band of sums in the first cell of a price row is not read as a fee
- [x] #3 no practice page loses a fee

## Implementation Notes

None.

## Outcome

- **Status**: completed

502 practice and regression pages: 14,409 of 14,697 found before and after, no page worse. On h11 to h13, the pages the
rules were written on (not a fresh result), the fees found stay the same (2,255 of 2,309). Accepted figures that are
right: h11 444 of 524 -> 444 of 519, h12 920 of 1,004 -> 920 of 997, h13 590 of 686 -> 591 of 647 (86.0% -> 91.3%).

## Issues Encountered

A first version refused every tax rate and lost six tax rates the gold set counts; only tax already in the price is
refused now.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.61-numbers-that-are-no-fee | 1537898 | 2026-12-24 | numbers refused by their printed form |
