---
id: SC-5.45
title: Second reading no longer crashes on pages with hundreds of values
status: Done
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.45-tall-ocr-strip"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/175"
created_date: "2026-12-18 00:45"
updated_date: "2026-12-18 00:36"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/verify.py
  - backend/tests/test_extraction_strategy.py
spec_ref: docs/adr/0003-extraction-toolchain.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a page with hundreds of fee values (an illustrative transaction-cost grid) crashed the whole document read; it is now read.

## Description

### Context
`verify.second_reading` crops every value box on a page and stacks the crops into one image for a single
Tesseract call. On a public JPMorgan ex-ante cost page with three dense grids (633 values) the strip was
53,809 px tall; Tesseract refuses images taller than 32,767 px ("Image too large") and the exception ended
`extract()` for the whole document.

### User Flow Impact
The analyst got a failed read for the document instead of its figures.

### Performance / Efficiency Impact
Same number of Tesseract calls on normal pages (one per page); one extra call per 30,000 px of crops.

### Proposed Approach
1. `_read_strips` stacks crops into strips of at most 30,000 px and reads each strip once.
2. `second_reading` uses it; results per value unchanged.

### Risks & Follow-ups
None known. Found on the fresh held-out set h2 of SC-17.20.

## Acceptance Criteria

- [x] #1 700 value crops are read in several strips, none taller than 32,767 px (test)
- [x] #2 existing extraction-strategy tests pass

## Implementation Notes

Measured in the SC-17.20 lab on the 34-page fresh held-out set: the JPMorgan grid page went from a crash
(0/633) to 499/633 figures found; every other page unchanged.

## Outcome

- **Status**: completed

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.45-tall-ocr-strip | 144eb80 | 2026-12-18 | split second-reading strip under the Tesseract limit, test |
