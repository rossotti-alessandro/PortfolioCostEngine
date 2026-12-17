---
id: SC-5.35
title: Term-sheet distribution fee without p.a. is a one-off entry cost
status: Done
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.35-termsheet-one-off-distribution"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/152"
created_date: "2026-12-16 22:20"
updated_date: "2026-12-16 22:11"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_termsheet_distribution.py
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A structured product's "Vertriebsgebühr bis zu 1.4859% des Emissionspreises" or "Vertriebskosten Max. 0.97% des Nominals" is a cost paid once at purchase, not every year.

## Description

### Context

SC-9.14 wide run (docs/research/QA_JUDGE.md, blocker 4). `parse_termsheet` stores every distribution
fee as `SP_ONGOING` (a yearly cost). Term sheets print two kinds:

- once, on the issue price or nominal: "Bis zu 1.4859% des Emissionspreises" (Julius Baer),
  "Max. 0.97% des Nominals" (BCV);
- yearly: "Up to 0.50% p.a." (Raiffeisen), "Up to 0.830% p.a. of the Issue Price" (Julius Baer).

The BCV fee was also read as an estimate (only "up to / bis zu / fino a" meant a maximum), so it was
counted in full every year.

### User Flow Impact

A one-off distribution fee shows as a one-off entry cost of the product; a yearly one stays yearly.
"Max." is read as a maximum like "up to".

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. `parsers.parse_termsheet`: a distribution fee whose text has no yearly marker (p.a., per annum,
   pro Jahr, annuo, par an) is `SP_ENTRY_COST` (FEE_TAXONOMY: entry cost "includes issuer margin and
   distribution fee", one-off). When the same term sheet also prints an entry cost or margin, the
   distribution fee is marked `included_in: SP_ENTRY_COST` so it is not counted twice.
2. "Max.", "maximum", "höchstens", "massimo" mark a maximum, like "up to".
3. Re-extract all 17 public term sheets before and after.

### Risks & Follow-ups

Distribution fees printed in a running paragraph (not a labelled row) are still not read.

## Acceptance Criteria

- [x] #1 Julius Baer 1.4859% and BCV 0.97% are one-off entry-cost maxima; the "p.a." fees stay SP_ONGOING.
- [x] #2 Unit tests for both kinds; no other term-sheet figure changes.

## Implementation Notes

- `parsers._YEARLY` (p.a., per annum, pro Jahr, jährlich, annuo/annua, par an, per year, yearly)
  decides SP_ONGOING; otherwise SP_ENTRY_COST.
- `parsers._UP_TO` adds Max., maximum, höchstens, massimo, au maximum, jusqu' to up to / fino a / bis zu.
- When the sheet also prints an entry cost or margin with a value, the one-off distribution fee gets
  `extra.included_in = "SP_ENTRY_COST"` (analysis already reads `included_in` for product rates).

## Outcome

- **Status**: completed
- All 17 public term sheets re-extracted before and after: two facts changed, both as intended.
  Julius Baer "Bis zu 1.4859% des Emissionspreises": SP_ONGOING -> SP_ENTRY_COST (maximum, not
  counted). BCV "Max. 0.97% des Nominals": SP_ONGOING estimated (counted every year) -> SP_ENTRY_COST
  maximum. The "p.a." fees (Raiffeisen 0.50%, Julius Baer 0.830%) are unchanged.

## Issues Encountered

- None.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.35-termsheet-one-off-distribution | b51e438 | 2026-12-16 | fix: one-off distribution fee is entry cost |
