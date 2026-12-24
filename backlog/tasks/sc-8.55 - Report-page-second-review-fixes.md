---
id: SC-8.55
title: "Report page: readable gaps, a saving that adds up, decisions only"
status: "Done"
assignee: []
owner: "Improve client reports and their settings"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-4c4g1i"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/262"
created_date: "2026-12-24 22:30"
updated_date: "2026-12-24 22:31"
labels:
  - frontend
dependencies: [SC-8.45]
parent_task_id: SC-8
priority: P2
paths_owned:
  - frontend/src/pages/Report.tsx
  - frontend/src/lib/it.ts
  - frontend/tests/e2e/report.spec.ts
spec_ref: docs/app/REPORT_OPTIONS.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: three findings of the second screen review on the client report page.

## Description

### Context
On a phone two "Not determined" cells touch. The three headline figures do not add up at a glance. The
decision log lists page views.

### User Flow Impact
The saving shows its own subtraction; the log shows decisions only.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Space between the amount columns; "Not determined" may wrap.
2. Under the saving: like-for-like today minus proposal, then what is due either way. Headline order stays.
3. Leave views out of the decision log; no inner scroll on a phone.

### Risks & Follow-ups
None. Views stay in the activity log.

## Acceptance Criteria

- [x] #1 At 390 px the two amount columns do not touch, in English and Italian
- [x] #2 The two amounts under the saving subtract to the saving
- [x] #3 The decision log shows no page views

## Implementation Notes

## Outcome

- **Status**: completed
- Checked by `frontend/tests/e2e/report.spec.ts` at 390 and 1280 px.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-4c4g1i | 20fe5928 | 2026-12-24 | Three fixes and their browser checks |

## Issues Encountered
