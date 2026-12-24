---
id: SC-5.59
title: Read tilted text and two prices in one cell
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.59-tilted-text-two-prices"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/196"
created_date: "2026-12-24 07:00"
updated_date: "2026-12-24 05:01"
labels:
  - extraction
dependencies:
  - SC-5.58
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/src/pce/extraction/layout.py
  - backend/tests/test_finder_statement_columns.py
  - backend/tests/test_finder_rate_minimum_cells.py
  - backend/tests/test_layout_tilted_text.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: fees on slightly tilted pages and in "0,90/25,00" cells are read, and statement tables give fewer false fees.

## Description

### Context
The fresh test set h11 (45 public pages, mostly client statements and yearly cost reports) was run once on the frozen
version: 521 of 576 fees found (90.5%), 432 of 587 accepted figures right. Its misses then showed four causes:

- text set 0.03 degrees off the horizontal was taken for a rotated watermark and dropped, whole tables included;
- a price list prints rate and minimum in one cell, "0,90/25,00" under "% vom Kurswert / Mindestentgelt": 30 fees;
- statement tables with a comment beside the header, a transactions table, or a fee column kept every column;
- "Trading fees ... investments | $20.00" was taken for an invested sum.

### User Flow Impact
More fees found and fewer balances, prices and values to dismiss on statements.

### Performance / Efficiency Impact
None.

### Proposed Approach
Tilt is measured against the font size (up to about half a degree is a row). A pair cell gives two figures only when a
title just above names both parts. A statement table with a fee column keeps that column only. Order sizes, invested
sums and opening or closing balances are no fees.

### Risks & Follow-ups
Headers over several lines (DAB, RBC, Edward Jones) and card purchases are still open. The h11 set is used up: a new
fresh set must confirm the gain.

## Acceptance Criteria

- [x] #1 tilted text is read, a watermark across the page is not
- [x] #2 both figures of a pair cell are read with their row label
- [x] #3 no practice page loses a fee

## Implementation Notes

Stacked on SC-5.58.

## Outcome

- **Status**: completed

502 practice and regression pages: 14,404 of 14,697 found before and after, no page worse, wrong figures marked sure
21 -> 21. The h11 pages, now used for tuning (not a fresh result): found 521 -> 557 of 576, accepted figures right
432 of 587 (73.6%) -> 444 of 524 (84.7%).

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.59-tilted-text-two-prices | fd57fa9 | 2026-12-24 | tilted text, rate/minimum cells, statement tables |
