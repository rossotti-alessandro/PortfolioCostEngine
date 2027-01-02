---
id: SC-8.63
title: One next step and no repeated facts in a review
status: "Done"
assignee: []
owner: "Simplify the whole FeeLens UI"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-c7hv8h"
pr: ""
created_date: "2027-01-01 20:10"
updated_date: "2027-01-01 20:04"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/**
  - docs/design/DESIGN_SYSTEM.md
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: Every screen of a cost review shows the one thing to do next, and says each fact once.

## Description

### Context
Ale, 1 Jan 2027: make the whole app easier and nicer. Photos of every screen on main (f487d77): the next step sits in a different place on each page and is absent on Costs; Costs shows the same layers as a chart and again as a table, says "incomplete" four times and has six boxed folds; Report always shows the PDF options and the log.

### User Flow Impact
One button in the review header, the same on all five steps, leads to the next open job. Costs is one answer card, one table with bars, then folds.

### Performance / Efficiency Impact
The chart library leaves the bundle.

### Proposed Approach
1. `lib/nextStep.ts`, pure and tested, used by the review header and the client record. 2. Costs: verdict inside the answer card, chart and ledger merged, no "Customise view". 3. Check values, Compare, Report: secondary lists folded.

### Risks & Follow-ups
No figure, total or wording of a caveat changes; only where it is shown.

## Acceptance Criteria

- [x] #1 The header names the first open job on every step, and the client record names the same one (unit test)
- [x] #2 Costs lists each layer once and keeps every figure, trace and caveat reachable (browser tests)
- [x] #3 No sideways scroll at 390, 820, 1280 and 1440 px, and no WCAG 2.2 AA fault

## Implementation Notes

## Outcome

- **Status**: completed
- `NextStep` in the review header and on the client record, same function (`lib/nextStep.ts`). Costs: one table, chart library removed. "Customise view" removed: folds do the same job.
- Checked 1 Jan 2027 on the SYNTHETIC demo: 69 unit tests, browser specs green incl. a11y and the new 820 and 1280 px widths.

## Issues Encountered

At 820 px the open cost table and the comparison were cut; fixed here (evidence label and bars from 1024 px).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-c7hv8h | f34f3a85 | 2027-01-01 | UI, tests, docs |
