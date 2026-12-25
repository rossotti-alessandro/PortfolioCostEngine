---
id: SC-5.78
title: The table model reads only the pages with a fee
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.78-table-model-fee-pages"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/296"
created_date: "2026-12-25 02:45"
updated_date: "2026-12-25 01:43"
labels:
  - extraction
dependencies: [SC-5.50]
parent_task_id: SC-5
priority: P2
paths_owned:
  - backend/src/pce/extraction/tablemodel.py
  - backend/src/pce/extraction/verify.py
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_tablemodel.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a long client statement is read a third faster, with the same figures.

## Description

### Context
The table model took 85 to 95% of the reading time of a statement and read every page, although it only names fees and
most pages of a statement have none. A file of more than 40 pages got no model at all.

### User Flow Impact
Less waiting after the upload of a statement. A long file with few fee pages now gets the model too.

### Performance / Efficiency Impact
See Outcome.

### Proposed Approach
Outside price lists, send the model only the pages with a fee already found or a line naming a cost beside a figure. The
40 page limit counts those pages.

### Risks & Follow-ups
A fee whose name and figure stand on different lines, on a page without any other fee, no longer gets the model.

## Acceptance Criteria

- [x] #1 pages without a fee are not sent to the model
- [x] #2 the grids keep the page numbers of the whole file
- [x] #3 no fee figure is lost on the public test pages

## Implementation Notes

Stored grids say which pages they cover; stores written before hold the whole file. `verify.COST_NAME` is now shared.

## Outcome

- **Status**: completed

Whole public statements, 2 at a time on 4 cores, seconds before and after: 388 -> 247 (39 pages), 135 -> 76 (27),
76 -> 63 (12), 73 -> 36 (11). The 56 page file, which got no model before, 16 -> 41. Fees: 502 practice pages (before
the second page rule was added, which only adds pages) and h11 to h16 and s1 the same.

## Issues Encountered

The model still needs 5 to 10 seconds a page on a CPU.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.78-table-model-fee-pages | 4c5b878 | 2026-12-25 | page choice, tests |
