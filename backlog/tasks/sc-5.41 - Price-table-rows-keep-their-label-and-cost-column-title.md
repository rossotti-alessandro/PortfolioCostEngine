---
id: SC-5.41
title: Price-table rows keep their own label and their cost-column title
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.41-price-table-row-labels"
pr: ""
created_date: "2026-12-17 00:40"
updated_date: "2026-12-17 00:33"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_fee_detection_leaks.py
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: In a price table whose row labels wrap into long notes, or whose rows name no fee word under a "Voci di costo" column, the finder dropped the figures (14 figures on one held-out Swiss page, 2 found).

## Description

### Context
Held-out gold loss analysis of 16-17 Dec (factory `--corpus gold`, digital). On Cornèr "Custodia e
amministrazione" p2 the finder found 2 of 14 figures: (1) "Spese di custodia e amministrazione titoli 0.40%"
wraps into "comprensive delle operazioni di corporate action ..."; the whole block passed 12 words, so it
became description and the row had no label; (2) rows such as "Invio Estratto Conto cartaceo" or
"Trasferimento titoli presso altre Banche" print no fee word; the table says so only in its label column
title "Voci di Costo".

### User Flow Impact
Custody rate, statement fees and transfer fees of the price list are missing from the review.

### Performance / Efficiency Impact
None measurable.

### Proposed Approach
1. A long wrapped block keeps the row's own line (on the value's row, at most 12 words) as the label; the rest
   stays description.
2. When label, column header and section title name no fee, the title of the row-label column (nearest line
   above with two or more cells, no values, no "Gratuita"-style cells) is added to the context.

Three other candidate rules were measured one by one and dropped: skipping "Gratuita" cells as column headers
(-1 held-out), section titles only left of the label column (-9 held-out, -14 ocrbench), transfer words as
fee words (no effect).

### Risks & Follow-ups
A non-fee table whose label column is titled with a cost word would now yield candidates; they stay
`fee_mention` (never counted until accepted).

## Acceptance Criteria

- [x] #1 SYNTHETIC tests: a wrapped row label keeps its own line; a row under a "Voci di costo" column is a fee, the same row under "Indirizzo" is not. Both fail on main.
- [x] #2 Held-out gold and ocrbench (digital, app, best pairing): better overall, no page worse by more than 1. (main db53d6f: held-out 842 -> 862 of 1,338, ocrbench 729 -> 736 of 813; one page -1 (Bordier p8), 10 pages better)

## Implementation Notes

## Outcome

- **Status**: completed. Held-out +20 figures, ocrbench +7.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.41-price-table-row-labels | 84d5f93 | 2026-12-17 | Wrapped row label keeps its line, cost-column title as context, tests |
