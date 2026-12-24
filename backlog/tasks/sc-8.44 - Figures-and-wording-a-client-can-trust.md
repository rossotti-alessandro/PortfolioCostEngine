---
id: SC-8.44
title: Figures and wording a client can trust
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-8.44-figures-and-wording"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/216"
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 20:44"
labels:
  - ux
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/lib/i18n.ts
  - frontend/src/lib/i18n.test.ts
  - frontend/src/lib/trail.test.ts
  - frontend/src/lib/types.ts
  - frontend/src/pages/Compare.tsx
  - frontend/src/pages/Internal.tsx
  - frontend/src/pages/Pipeline.tsx
  - frontend/src/pages/Report.tsx
  - frontend/src/components/SourceCrop.tsx
  - frontend/tests/e2e/feelens.spec.ts
  - backend/src/pce/demo/spec.py
  - backend/tests/test_check_plan.py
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

- [x] #1 No server text prints a comma as thousands separator
- [x] #2 The check list explains a figure scaled to a year
- [x] #3 Hidden costs without an estimate read Not determined, never CHF 0
- [x] #4 The Italian decision card, formulas and check names are Italian

## Implementation Notes

## Outcome

One rule in tm() gives every server amount the Swiss separator. The check list says when a fee was scaled to a year. Unknown hidden costs read Not determined. Italian wording from PR 162 is included, so that PR can be closed. The VAT value labelled with the stamp duty line is a reading problem and stays with the fee reading thread.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.44-figures-and-wording | 476984f | 2026-12-24 | see Outcome |
