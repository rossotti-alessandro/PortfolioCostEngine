---
id: SC-8.38
title: Client PDF leads with the all-in total, then like-for-like
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-8.38-pdf-all-in-headline"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/146"
created_date: "2026-12-16 19:05"
updated_date: "2026-12-16 19:16"
labels:
  - report
dependencies: [] # stacked on SC-8.37 (same file); merge after it
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/report.py
  - backend/tests/test_report_pdf_qa.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/privacy.md"]
---

> **One-liner**: the client PDF headline shows the same all-in annual cost as the dashboard, and labels the like-for-like figure used for the saving separately.

## Description

### Context
The SC-9.13 QA run found the client PDF headline "Current known annual cost" at CHF 53,689 while the dashboard shows CHF 54,526 under the same name. The PDF printed the like-for-like figure (Swiss stamp duty left out, because it applies at any Swiss bank). Ale chose on 2026-12-16 (decision card in thread "Verify FeeLens works with LLM-judge QA"): all-in total first, then like-for-like.

### User Flow Impact
The client sees one number for today's cost in the app and the PDF. The saving still compares like-for-like costs, and the PDF says which costs are left out of that comparison and why.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. `report.py`: the "today" KPI tile reads `current.total_known` (all-in) with label "Current annual cost, all-in".
2. When the like-for-like total differs, a line under the tiles names the like-for-like totals and the costs left out (fee labels from `current.atoms` in `EXCLUDED_FROM_COMPARISON`), with an Italian translation.
3. The layer table keeps the like-for-like heading. No formula changes.

### Risks & Follow-ups
- Presentation only: no change to `finance/` or `analysis.py` numbers.

## Acceptance Criteria

- [x] #1 With stamp duty present, the PDF headline equals `current.total_known` and the like-for-like line names stamp duty, in EN and IT.
- [x] #2 Without excluded costs, no like-for-like line is printed.

## Implementation Notes

## Outcome

- **Status**: completed
- Headline tile = `current.total_known` (dashboard total). Like-for-like line names left-out costs (stamp duty) with both like-for-like totals. 2 new tests in `test_report_pdf_qa.py`; 52 report tests pass. Presentation only: no formula changed.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.38-pdf-all-in-headline | f8da686 | 2026-12-16 | all-in headline + like-for-like line |
