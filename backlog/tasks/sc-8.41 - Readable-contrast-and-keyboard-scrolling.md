---
id: SC-8.41
title: Readable contrast and keyboard scrolling
status: "Done"
assignee: []
owner: "Make FeeLens state of the art and review-ready"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-kg81p2"
pr: ""
created_date: "2026-12-24 03:10"
updated_date: "2026-12-24 12:08"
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

- [x] #1 The audit reports no contrast, keyboard or list-markup violation on the 14 pages, desktop and phone.
- [x] #2 Browser tests pass.

## Implementation Notes

Darker `--color-subtle` and `--color-warning`; `scrollable` in `ui.tsx` for boxes that scroll on their own; plain markup on the Costs side list; labels contain the visible text. Also touched: `Shell.tsx`, `Costs.tsx`, `Documents.tsx`, `Compare.tsx`, `Report.tsx`, `Catalogue.tsx`, DESIGN_SYSTEM.md.

## Outcome

- **Status**: complete
- axe-core reports no contrast, keyboard or list-markup violation on 14 pages at 1440 and 390 px.
- Backend tests, unit tests, build and all browser specs pass.

## Issues Encountered

axe still lists the account menu under its label rule, because of the decorative initial. A manual screen-reader pass is open.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-kg81p2 | 33e73fe | 2026-12-24 | fix(ui): readable contrast and keyboard scrolling (SC-8.41) |
