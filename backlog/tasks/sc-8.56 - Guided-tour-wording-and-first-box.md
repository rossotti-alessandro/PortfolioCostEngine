---
id: SC-8.56
title: Guided tour wording and first box
status: "Done"
assignee: []
owner: "Add guided tour for first users"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-8csocs"
pr: ""
created_date: "2026-12-24 22:32"
updated_date: "2026-12-24 22:29"
labels:
  - ux
dependencies: []
parent_task_id: SC-8
priority: P2
paths_owned:
  - frontend/src/components/Tour.tsx
  - frontend/src/lib/tour.ts
  - frontend/src/lib/tour.test.ts
  - frontend/tests/e2e/tour.spec.ts
spec_ref: .claude/rules/frontend.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: every tour step boxes what its text talks about, in words that fit phone and desktop.

## Description

### Context
The second screen review (24 Dec 2026) found that step 1 speaks of today's work but boxes the tabs, step 6 promises a control that is not in its box, and two steps say "drop" and "click" on a phone.

### User Flow Impact
Step 1 boxes "Needs you today" (the tabs when there are no clients yet). Steps 3, 5 and 6 are reworded, in English and Italian.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
One `data-tour` attribute on the board, texts in `lib/tour.ts` and `lib/it.ts`.

### Risks & Follow-ups
None.

## Acceptance Criteria

- [x] #1 Step 1 boxes the "Needs you today" list when there are clients
- [x] #2 No step names a control outside its box, or a gesture that only one device has

## Implementation Notes

## Outcome
- **Status**: completed. A browser test checks the first box with clients at 1440 px and 390 px.

## Issues Encountered
`main` failed the "tu, never voi" test after #251 and #260 crossed: two Italian sentences are corrected here, because the gate blocks every PR until then.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-8csocs | cdda267c | 2026-12-24 | see Outcome |
