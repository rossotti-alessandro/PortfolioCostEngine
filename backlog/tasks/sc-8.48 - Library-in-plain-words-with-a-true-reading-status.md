---
id: SC-8.48
title: Library in plain words with a true reading status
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
priority: P2
paths_owned:
  - "backend/src/pce/api.py"
  - "backend/tests/test_api.py"
  - "frontend/src/pages/Catalogue.tsx"
  - "frontend/src/lib/it.ts"
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs:
  - ".claude/rules/frontend.md"
---

> **One-liner**: The library says in plain words what each document proves and whether FeeLens reads it today.

## Description

### Context

The table prints field names such as `as_of_date`, internal priorities and "Parsed in demo" or "Planned". The
list of document types that are read is typed by hand in the API and has fallen behind the parsers.

### User Flow Impact

- Plain field names, no internal priority, status "Read automatically" or "Fees found, a person checks".
- Phone: a list instead of a clipped table.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Derive the status from the parser table.
2. Label the fields in the page.

### Risks & Follow-ups

None.

## Acceptance Criteria

- [ ] #1 The status of every document type follows the parsers, checked by a test
- [ ] #2 No snake_case or internal priority on screen, EN and IT
- [ ] #3 Readable at 390 px without sideways scrolling

## Implementation Notes

## Outcome

- **Status**: open

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
