---
id: SC-8.40
title: Check only the figures that need a person by area
status: "Done"
assignee: []
owner: "Make FeeLens state of the art and review-ready"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-kg81p2"
pr: ""
created_date: "2026-12-24 02:24"
updated_date: "2026-12-24 11:43"
labels:
  - review
dependencies: ["SC-8.39"]
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/check_plan.py
  - backend/tests/test_check_plan.py
  - frontend/src/pages/CheckPlan.tsx
  - frontend/src/pages/Report.tsx
  - frontend/src/components/Shell.tsx
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs: [".claude/rules/frontend.md", ".claude/rules/finance.md"]
---

> **One-liner**: the analyst accepts the few figures behind the total that need a person, area by area, instead of facing every value read.

## Description

### Context
The report page says "111 values still need a person" for the synthetic demo, although 14 cost lines make the total and most passed two readers. Nothing says which areas are fine.

### User Flow Impact
Check values opens on a short list: how much of the cost is covered, each area with its state, and the figures to accept with one click. All values by document stay one click away.

### Performance / Efficiency Impact
No measurable impact: the new fields are derived from data the request already loads.

### Proposed Approach
1. `check_plan.py`: pure function over the analysis payload. Figures behind the counted lines and positions are confirmed, passed or to check, with reasons, following the firm's review policy.
2. Optional measured probability per figure (`p_right`) from the accuracy thread. No percentage is shown until it is measured.
3. The check page, the step badge and the report checklist read the plan.

### Risks & Follow-ups
The plan never changes an amount. The measured probability arrives with a separate story.

## Acceptance Criteria

- [x] #1 The plan lists only figures behind counted lines and positions, and its amounts add up to the known cost.
- [x] #2 A figure flagged by the reader is always in the list, under every review policy.
- [x] #3 Accepting the listed figures empties the list and is logged per value with the person's name.
- [x] #4 No accuracy percentage is shown while no measured probability exists.

## Implementation Notes

`pce/check_plan.py` is a pure function over the analysis payload; it never changes an amount. A measured probability (`review.p_right`, SC-17.24/17.25) can only add a check, never remove one. Also touched: `api.py`, `it.ts`, `Report.tsx` (excluded costs are named).

## Outcome

- **Status**: complete
- The review page opens on the few figures that need a person, by area; the report shows how much of the cost needs no further check and says "not measured" while no measured accuracy exists.
- Backend tests, unit tests, build and all browser specs pass.

## Issues Encountered

The accuracy model was never tested on billed fees or fund costs, so a normal client shows no accuracy yet. On nine real statements and cost reports its 0.9 rule was right 82% of the time (measured in SC-17.25).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-kg81p2 | 038d138 | 2026-12-24 | feat(review): short list of figures to accept, by area (SC-8.40) |
| claude/project-thread-kg81p2 | ffea41d | 2026-12-24 | fix(review): heading order on the check list (SC-8.40) |
| claude/project-thread-kg81p2 | 79c4900 | 2026-12-24 | feat(review): measured score, pages to read by eye (SC-8.40) |
| claude/project-thread-kg81p2 | 83f4cf0 | 2026-12-24 | fix(ui): report names costs left out of the comparison (SC-8.40) |
| claude/project-thread-kg81p2 | a5ee51b | 2026-12-24 | fix(review): score only what was tested, name its limits (SC-8.40) |
| claude/project-thread-kg81p2 | b23c218 | 2026-12-24 | fix(review): say when the accuracy is not measured (SC-8.40) |
