---
id: SC-8.60
title: Readable checks on a phone, next step on the report, five-year saving
status: "Done"
assignee: []
owner: "Perfect phone scan to final report"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-8eaxm0"
pr: ""
created_date: "2026-12-25 01:10"
updated_date: "2026-12-25 01:34"
labels:
  - "frontend"
  - "backend"
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "frontend/src/pages/Report.tsx"
  - "frontend/src/pages/Compare.tsx"
  - "frontend/src/components/SourceCrop.tsx"
  - "backend/src/pce/finance/scenarios.py"
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs:
  - ".claude/rules/finance.md"
  - ".claude/rules/frontend.md"
---

> **One-liner**: On a phone the analyst can read the figure to accept, sees the saving first and knows the next step to the report.

## Description

### Context

On a phone the source line was about 4 px high, the saving was the third card, and what was left to do came after a long preview. The report's main button was the PDF even with figures still to check. The comparison stopped at the first year.

### User Flow Impact

The source line opens enlarged at the amount. The report starts with what is left and one filled button: check, approve, then PDF. A PDF that nobody approved is called a draft on its button. Compare and the PDF show the saving over five years.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. `scenarios.compare`: `five_year_net` = 5 x annual saving - switching costs. No growth, no interest; shown only when there is a saving, with its bound and its assumption.
2. `SourceCrop`, `Report`, `Compare`, `ScoreReview`, `report.py`.

### Risks & Follow-ups

A price or volume change breaks the five equal years; the assumption is printed beside it.

## Acceptance Criteria

- [x] #1 Phone path in Italian passes (`phone-report.spec.ts`), no sideways scroll.
- [x] #2 Five-year figure tested in `test_engine.py`; totals and annual saving unchanged.

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

| Issue | Severity | Root Cause | Resolution | Prevention |
| ----- | -------- | ---------- | ---------- | ---------- |
| Client PDF failed when no saving may be claimed | High | `saves` was set only when a saving is claimed; CI caught it | Starts as `False` | `test_one_off_total.py`; run every test that calls `render_client_report` |

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-8eaxm0 | 7bf71bc4 | 2026-12-25 | Report next step, readable checks, five-year saving |
