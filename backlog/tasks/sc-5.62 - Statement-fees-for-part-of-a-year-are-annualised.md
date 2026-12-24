---
id: SC-5.62
title: Statement fees for part of a year are annualised
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-5.62-statement-fee-period"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/208"
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 20:44"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/analysis.py
  - backend/tests/test_statement_period.py
  - backend/src/pce/evaluation/realistic/pack.py
  - frontend/src/lib/it.ts
  - frontend/src/lib/i18n.test.ts
  - docs/research/E2E_RUN.md
  - docs/design/SYSTEM_DESIGN.md
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: the period printed in a statement's fee heading is read, so nine months of fees are no longer shown as the annual cost.

## Description

### Context
Found by the QA judge run of 2026-12-24. Both SYNTHETIC statements print 'Fees and commissions charged 01.01.2026 - 30.09.2026'. The reader does not keep that period, so the engine counts CHF 27,737.09 of nine-month fees as a full year. The engine already annualises cost reports (x 365/days); statements never reach that rule. The headline CHF 54,526 is about CHF 9,300 too low, and the 'expected' total of the E2E pack is the engine's own output, so no test could see it.

### Proposed Approach
1. build_profile reads two dates in a fee-section heading as the fee period. 2. The engine's existing rule does the rest. 3. Fees without any period get a check: counted as printed, the year is not confirmed.

## Acceptance Criteria

- [x] #1 The fee period of EN, DE and IT statement headings is read, digital and OCR spacing
- [x] #2 The two-bank pack's billed fees equal printed fees x 365/273, checked by hand arithmetic in a test
- [x] #3 Billed fees with no printed period raise a check
- [x] #4 Public corpus diff: only documents with a printed fee period change

## Implementation Notes

## Outcome

Fee headings in EN, DE, IT and FR set the fee period; the existing x 365/days rule does the rest. The 16-file pack moves from CHF 54,526.22 to CHF 63,873.52. Fees without a printed period now raise a check. None of the 395 public specimens prints such a heading, so no other result changes.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.62-statement-fee-period | 64f8d22 | 2026-12-24 | fee period read, check for missing period |
