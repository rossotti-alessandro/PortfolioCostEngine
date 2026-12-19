---
id: SC-5.39
title: An all-in fee heading opens its own price-list section
status: "Done"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.39-all-in-fee-heading"
pr: ""
created_date: "2026-12-16 23:30"
updated_date: "2026-12-16 23:42"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_extraction_correctness.py
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A Swiss price list prints an "All-in-Fee" table right after the "Beratungsgebühr / Monitoring" table; `parse_tariff` booked the all-in rates (1.30%, 0.90%, minimum CHF 5,000) as advisory fees.

## Description

### Context
Found while checking SC-5.38 on the held-out gold page APPKB "Konditionen Anlagelösungen" p1. "All-in-Fee"
matched no rule pattern, so it stayed a sub-heading of the open advisory section and its rows took the
`ADVISORY_FEE` code (and the advisory tier keys).

### User Flow Impact
An all-in fee replaces custody and brokerage (`candidates.py` wraps them); booked as advisory it adds
to them instead, and the analyst sees two advisory tariffs.

### Performance / Efficiency Impact
None.

### Proposed Approach
Add an "all-in" pattern to `_RULE_PATTERNS`, mapped to the existing taxonomy code `ALL_IN_FEE`, before
the advisory pattern. No taxonomy change.

### Risks & Follow-ups
A row label containing "all in" as plain words is rare in price lists; the pattern needs "all-in" or "all in"
as a whole word.

## Acceptance Criteria

- [x] #1 SYNTHETIC test: rows under "All-in-Fee" after an advisory table get `ALL_IN_FEE`; the advisory rows keep `ADVISORY_FEE`.
- [x] #2 Factory (held-out gold + ocrbench, digital): only the intended facts change. (131 pages: 3 facts on the APPKB page change code from ADVISORY_FEE to ALL_IN_FEE, nothing else; found 851 -> 851, accepted wrong 55 -> 55; with SC-5.27 the three rules also show "All-in-Fee › …" labels)

## Implementation Notes

Fee-classification change in extraction (existing code, no taxonomy semantics change); flagged for Ale's review.

## Outcome

- **Status**: completed. All-in tariff rows are classified as all-in fees.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.39-all-in-fee-heading | 09e0ef3 | 2026-12-16 | All-in heading maps to ALL_IN_FEE, SYNTHETIC test |
