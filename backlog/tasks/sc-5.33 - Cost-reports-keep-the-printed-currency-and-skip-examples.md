---
id: SC-5.33
title: Cost reports keep the printed currency and skip worked examples
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.33-cost-report-currency-examples"
pr: ""
created_date: "2026-12-16 21:50"
updated_date: "2026-12-16 21:38"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_cost_report_currency.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A cost report line "Custody Fee EUR 500" in a worked example no longer becomes an observed CHF 500 custody fee in the client's total.

## Description

### Context

SC-9.14 wide run (docs/research/QA_JUDGE.md, blocker 2): the Nexent Bank ex-ante cost disclosure prints
"ANNEX III – Example of cumulative effect of costs and charges" with "Custody Fee | EUR 500". The
cost-report parser stored it as an observed custody fee of CHF 500: the currency came from the document
profile (none, so CHF), and an example was treated as the client's own charge. `analysis` counts every
`fee_observed` fact, so the example reached the total.

### User Flow Impact

The analyst no longer sees an invented CHF 500 custody fee. The example figures stay visible as values
read from the page (fee mentions), never counted.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. `parsers._fee_fact`: take the currency printed in the value's cell, or in the cell just before it,
   before the profile currency.
2. `parsers.parse_cost_report`: from a line that introduces a worked example (example, Beispiel,
   esempio, exemple, illustration, assumed/hypothetical investment) to the end of that page, rows are
   not observed fees.
3. Re-extract every cost report and statement in the specimen corpus before and after; review each
   change.

### Risks & Follow-ups

A real ex-post report that prints "example" mid-page would lose the rows below it on that page; the
corpus diff checks for this.

## Acceptance Criteria

- [ ] #1 Nexent: no observed custody fee; a cost report printing "EUR 500" stores EUR.
- [ ] #2 Unit tests for both rules; a corpus diff shows no observed fee lost on an ex-post report.

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
