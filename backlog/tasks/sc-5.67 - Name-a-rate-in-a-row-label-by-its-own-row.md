---
id: SC-5.67
title: Name a rate in a row label by its own row
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.67-row-label-over-rate"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/217"
created_date: "2026-12-24 18:30"
updated_date: "2026-12-24 18:43"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P2
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_finder_statement_columns.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: "VAT 8.1% on fees" is no longer labelled with the name of the row above it.

## Description

### Context
On a list of billed fees, the rate inside a row label ("VAT 8.1% on fees | 1'030.44") took the label of the row above it
("Swiss federal stamp duty | 424.72") as its column title. It was shown as "VAT | Swiss federal stamp duty". The QA
thread found it on the SYNTHETIC two-bank pack; it happened in all four languages.

### User Flow Impact
The analyst reads the right name beside the rate.

### Performance / Efficiency Impact
None.

### Proposed Approach
When a figure stands inside the first cell of its row, after words, and the row prints its value further right, the
label of an earlier row is no column title for it.

### Risks & Follow-ups
None.

## Acceptance Criteria

- [x] #1 the rate carries only the words of its own row and its section
- [x] #2 no practice page changes

## Implementation Notes

None.

## Outcome

- **Status**: completed

The four Swiss layouts of the SYNTHETIC statements name the rate "VAT", "MWST", "IVA" and "TVA" only. The 502 practice
and regression pages find the same 14,409 of 14,697 fees and accept the same 13,835 figures.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.67-row-label-over-rate | d7702be | 2026-12-24 | a row label is no column title |
