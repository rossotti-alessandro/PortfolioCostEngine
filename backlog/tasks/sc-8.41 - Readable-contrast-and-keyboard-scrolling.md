---
id: SC-8.41
title: Readable contrast and keyboard scrolling
status: "In Progress"
assignee: []
owner: "Make FeeLens state of the art and review-ready"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-kg81p2"
pr: ""
created_date: "2026-12-24 03:10"
updated_date: "2026-12-24 12:06"
labels:
  - ui
dependencies: ["SC-11.25"]
parent_task_id: SC-8
priority: P2
paths_owned:
  - frontend/src/index.css
  - frontend/src/styles/tokens.css
  - frontend/src/components/ui.tsx
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: small grey and amber text is readable for everyone, and the keyboard reaches every scrolling box.

## Description

### Context
An automated WCAG 2.1 AA audit (axe-core, 14 pages, desktop and phone) found small grey text at 3.6:1 and amber badges at 4.1:1, below the required 4.5:1, on every page; scrolling boxes the keyboard could not reach; a list with invalid markup on Costs.

### User Flow Impact
Same screens, darker small text.

### Performance / Efficiency Impact
No measurable impact: colours and attributes only.

### Proposed Approach
1. Darker `--color-subtle` and `--color-warning`.
2. `scrollable` on boxes that scroll on their own.
3. Plain markup on the Costs side list; labels that contain the visible text.

### Risks & Follow-ups
Automated checks find about a third of accessibility problems; a manual screen-reader pass is still open.

## Acceptance Criteria

- [ ] #1 The audit reports no contrast, keyboard or list-markup violation on the 14 pages, desktop and phone.
- [ ] #2 Browser tests pass.

## Implementation Notes

## Outcome

- **Status**: partial

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
