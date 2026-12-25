---
id: SC-5.79
title: The date of a long statement is the one its titles repeat
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.79-statement-date"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/297"
created_date: "2026-12-25 03:10"
updated_date: "2026-12-25 01:51"
labels:
  - extraction
dependencies: [SC-5.77]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_holdings_reader.py
spec_ref: docs/research/GOLD_SET.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: a long statement is dated by its titles, not by the first date in its text.

## Description

### Context
Of 40 public pages read as whole documents, 7 got a wrong date: the first line with a word such as "évaluation" or
"as of" won, for example the day a risk profile was made.

### User Flow Impact
The analyst sees the right statement date. Amounts in other currencies are converted at that date.

### Performance / Efficiency Impact
None.

### Proposed Approach
On statements, a date that titles state at least twice wins. A price list that turns out to be a statement gets a date
too. "06/30/24" is read as 30 June, before it gave the impossible 2024-30-06.

### Risks & Follow-ups
Two dates stay wrong: a student fund report with several "as of" dates, and a sample of several statements.

## Acceptance Criteria

- [x] #1 a date in a sentence does not beat the one the titles repeat
- [x] #2 a short American date keeps its month

## Implementation Notes

None.

## Outcome

- **Status**: completed

The 40 public pages, read as whole documents: right 30 -> 37, wrong 7 -> 2. Single pages unchanged, 31 right and 0
wrong. The rule was written on these pages, so this is not a fresh result.

## Issues Encountered

None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.79-statement-date | a206494 | 2026-12-25 | title dates, tests |
