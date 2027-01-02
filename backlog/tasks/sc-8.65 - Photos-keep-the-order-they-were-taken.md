---
id: SC-8.65
title: Scanned photos keep the order they were taken
status: "Done"
assignee: []
owner: "Fix fee type and product labelling"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-8.65-photo-order"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/359"
created_date: "2027-01-02 20:40"
updated_date: "2027-01-02 19:27"
labels:
  - frontend
dependencies: [SC-8.59]
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/components/ScanDialog.tsx
  - frontend/tests/e2e/scan.spec.ts
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: two photos added quickly one after the other can no longer swap pages.

## Description

### Context
Each photo is made smaller on the phone before it becomes a page. Two additions ran at the same time, so the second could finish first and become page 1. The scan test failed for this reason on PR 352 and PR 358, and 1 time in 3 on a local run.

### User Flow Impact
- Pages are always in the order of the photos.
- A retake always replaces the page it was started from.

### Performance / Efficiency Impact
None: photos of one addition were already prepared one at a time.

### Proposed Approach
- Additions wait for each other; the page to replace is fixed when the photo arrives.

### Risks & Follow-ups
- none known

## Acceptance Criteria

- [x] #1 a first photo that takes longer to prepare still becomes page 1
- [x] #2 retake, edges and saving work as before

## Outcome

The scan test now makes the first photo slow on purpose. It failed on the old code and passed 7 of 7 runs with the fix.

## Branch & Commits

| Branch | Hash | Date | Description |
|---|---|---|---|
| claude/sc-8.65-photo-order | 6a626012 | 2027-01-02 | additions wait for each other, test with a slow first photo |
