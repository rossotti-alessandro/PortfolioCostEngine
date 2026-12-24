---
id: SC-8.49
title: Guided tour at the first sign-in
status: "In Progress"
assignee: []
owner: "Add guided tour for first users"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-8csocs"
pr: ""
created_date: "2026-12-24 21:30"
updated_date: "2026-12-24 21:12"
labels:
  - ux
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/components/Tour.tsx
  - frontend/src/lib/tour.ts
  - frontend/src/lib/tour.test.ts
  - frontend/tests/e2e/tour.spec.ts
  - frontend/tests/e2e/global-setup.ts
spec_ref: .claude/rules/frontend.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: a new person is shown the whole flow on a demo client, with a box around each thing explained.

## Description

### Context
Nothing introduces the app: after the first sign-in a new person lands on an empty client list.

### User Flow Impact
First sign-in: a welcome dialog offers the tour, in English or Italian. Each step opens the real screen, boxes one element and explains it. "Take the tour" in the account menu starts it again.

### Performance / Efficiency Impact
No measurable impact when the tour is closed. No new dependency.

### Proposed Approach
1. `lib/tour.ts`: the steps, filtered by what the person's role may do.
2. `components/Tour.tsx`: welcome dialog, box and card. Elements are found by `data-tour`.
3. The demo client is the existing SYNTHETIC seed, loaded only when the person starts the tour.

### Risks & Follow-ups
"Seen" is kept per browser, so a second device offers the tour once more.

## Acceptance Criteria

- [ ] #1 The tour is offered once, at the first sign-in, also to the first admin after installation
- [ ] #2 Every step finds its element at 1440 px and 390 px, in English and Italian
- [ ] #3 Roles see only steps they can use; a read-only person never loads the demo
- [ ] #4 Existing browser tests stay green

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
