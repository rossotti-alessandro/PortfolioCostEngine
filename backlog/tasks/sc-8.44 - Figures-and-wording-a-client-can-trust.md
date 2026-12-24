---
id: SC-8.44
title: Figures and wording a client can trust
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 5
branch: "claude/sc-8.44-figures-and-wording"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 17:45"
labels:
  - ux
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/analysis.py
  - backend/src/pce/check_plan.py
  - backend/src/pce/pipeline_view.py
  - frontend/src/lib/it.ts
  - frontend/src/lib/trail.ts
  - frontend/src/components/Trace.tsx
  - frontend/src/pages/Costs.tsx
  - frontend/src/pages/CheckPlan.tsx
  - frontend/src/pages/Documents.tsx
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: amounts use the Swiss format everywhere, a scaled figure says so where it is checked, unknown hidden costs are not headlined as zero, and Italian screens hold no English.

## Description

### Context
QA judge run of 2026-12-24: 54 of 75 findings were real. These are the wording and format ones outside the client report (SC-8.42) and the phone layout (SC-8.43).

### Proposed Approach
One Swiss formatter for server texts; reuse the Italian trail wording of PR 162; small text fixes.

## Acceptance Criteria

- [ ] #1 No server text prints a comma as thousands separator
- [ ] #2 The check list explains a figure scaled to a year
- [ ] #3 Hidden costs without an estimate read Not determined, never CHF 0
- [ ] #4 The Italian decision card, formulas and check names are Italian

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
