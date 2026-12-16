---
id: SC-5.31
title: Unit-less figures under a percent header are rates
status: "In Progress"
assignee: []
owner: "Build complete gold set for benchmarks"
model: "claude-opus-5-5"
progress: 5
branch: "claude/project-thread-sptync"
pr: ""
created_date: "2026-12-16 21:05"
updated_date: "2026-12-16 20:56"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/finder.py
  - backend/tests/test_extraction_strategy.py
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A cost table that prints the unit once in its row or column header ("Einstiegskosten ... in %", "Ongoing (%)") gets its figures read as rates, not as amounts, so "0.42" is 0.42% and not CHF 0.42.

## Description

### Context
On the held-out gold pages (SC-17.18) 70 of 623 printed rates were found by the app only as amounts: the
finder sets `rate_pct` only when the "%" sits next to the number. Insurance KIDs (Allianz RIY composition:
"Einmalige Kosten ohne Risikokosten in %" with bare "0,42") and fee reports with "Ongoing (%)" columns
(Morningstar) print the unit once in the header. The figure then shows as an amount, and the scorer cannot
pair it with the printed rate.

### User Flow Impact
The analyst sees "0.42 %" instead of "0.42" with no unit (or a currency); a rate is never added as money.

### Performance / Efficiency Impact
None.

### Proposed Approach
In `finder.find_fees`, a number with no unit and no currency, at most 100, whose own row label or column
header carries a percent marker ("in %", "(%)", "[%]", "% p.a.") and no currency, is a `rate_pct`.
Tuned on the dev half of the gold pages only (Allianz), measured on the held-out half (Morningstar) and on
ocrbench and KID gold for regressions.

### Risks & Follow-ups
A header that names both units ("in CHF / in %") is left alone.

## Acceptance Criteria

- [ ] #1 Unit-less figures under a percent row label or column header are `rate_pct`; under a currency header they stay amounts.
- [ ] #2 Factory on the gold pages: held-out half not worse, found up on the affected families; ocrbench and KID gold not worse.
- [ ] #3 A test covers both header placements and the currency guard.

## Implementation Notes

## Outcome

- **Status**:

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
