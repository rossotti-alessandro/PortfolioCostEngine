---
id: SC-8.49
title: Guided tour at the first sign-in
status: "Done"
assignee: []
owner: "Add guided tour for first users"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-8csocs"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/239"
created_date: "2026-12-24 21:30"
updated_date: "2026-12-24 21:50"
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
  - backend/src/pce/firm_stats.py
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

- [x] #1 The tour is offered once, at the first sign-in, also to the first admin after installation
- [x] #2 Every step finds its element at 1440 px and 390 px, in English and Italian
- [x] #3 Roles see only steps they can use; a read-only person never loads the demo
- [x] #4 Existing browser tests stay green

## Implementation Notes
- Outside the owned paths: one `data-tour` attribute per page, the tour's entry in `Shell.tsx`, its Italian texts, and "Not now" in two sign-in tests.
- `firm_stats`: demo clients leave the firm overview once a real review is analysed, because the tour loads them in a real installation.

## Outcome
- **Status**: completed. Welcome dialog plus up to 10 steps, checked at 1440 px (EN) and 390 px (IT) by a browser test that fails when a step does not find its element.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-8csocs | d5ee4f6 | 2026-12-24 | see Outcome |
