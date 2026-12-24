---
id: SC-8.46
title: Cost reviews list with search, filters and what needs you
status: To Do
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-24 21:00"
updated_date: "2026-12-24 21:00"
labels:
  - "ui"
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "frontend/src/pages/Prospects.tsx"
  - "frontend/src/pages/FirmStats.tsx"
  - "frontend/src/lib/it.ts"
  - "frontend/tests/e2e/**"
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs:
  - ".claude/rules/frontend.md"
---

> **One-liner**: The cost reviews screen works as a list for many clients: search, filter by status, sort by any column.

## Description

### Context

The list has no search, filter or sort, so it stops working beyond a dozen reviews. Three how-to boxes and a
long intro stay on screen for ever, and on a phone each review is a card inside a card.

### User Flow Impact

- Search by name or code, filter by status with counts, sort by column; the choice stays in the address.
- The how-to boxes show only while there is no review; the demo button moves to the empty state and a menu.
- Phone: one list, no nested cards.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Client-side filter and sort on the rows the API already returns.
2. URL parameters `q`, `status`, `sort`.

### Risks & Follow-ups

Beyond some hundred reviews the list needs paging on the server.

## Acceptance Criteria

- [ ] #1 Search, status filter and sort work together and survive a reload
- [ ] #2 A cost that is not determined sorts last, never as zero
- [ ] #3 No page scrolls sideways at 390, 820, 1280 and 1440 px

## Implementation Notes

## Outcome

- **Status**: open

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
