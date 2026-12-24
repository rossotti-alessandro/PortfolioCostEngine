---
id: SC-5.57
title: Read both ends of cost ranges and paired amounts
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.57-doubtful-figures"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/193"
created_date: "2026-12-24 05:10"
updated_date: "2026-12-24 04:14"
labels:
  - extraction
dependencies:
  - SC-5.55
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/numbers.py
  - backend/tests/test_number_pairs.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a fact sheet's "Total costs 556 - 735 EUR" and a price list's "min./max. 400/750 kr." give both amounts.

## Description

### Context
The misses of the last fresh set (h10, 41 pages, now used up and free for tuning) showed amounts the app never read:
the low end of the total-costs range of insurance fact sheets, a minimum and maximum around a slash, two currencies
around a slash, and a number glued to "min.".

### User Flow Impact
These fees now appear with their label and evidence.

### Performance / Efficiency Impact
None.

### Proposed Approach
A total-costs row (13 languages) keeps both ends of each money range, whatever their size. `find_numbers` reads an
amount pair whose currency is printed once after it, or once on each side; dates, years and fractions stay out.

### Risks & Follow-ups
The branch name is from a first idea, a model that flags doubtful figures. It matched the probability merged with
SC-17.24 without improving it (AUROC 0.935 against 0.939 on unseen issuers), so it was dropped.

## Acceptance Criteria

- [x] #1 both ends of a total-costs range are read, with and without a currency
- [x] #2 "400/750 kr." and "5 zł/1 EUR" give two amounts; "01/2025" and "1/2" give none
- [x] #3 no practice page gets worse

## Implementation Notes

Stacked on SC-5.55 (PR 189).

## Outcome

- **Status**: completed

h10 (seen, so no longer a fresh measure): missed fees 59 -> 36 of 1,274. Practice and regression pages: 14,403 -> 14,404
of 14,697, no page worse, wrong accepted figures unchanged (21).

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.57-doubtful-figures | df06402 | 2026-12-24 | cost ranges and amount pairs |
