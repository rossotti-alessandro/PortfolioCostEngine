---
id: SC-8.62
title: Show the app the columns of a table it could not read
status: "Done"
assignee: []
owner: "Perfect phone scan to final report"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-8eaxm0"
pr: ""
created_date: "2026-12-25 04:15"
updated_date: "2026-12-25 04:01"
labels:
  - "frontend"
  - "backend"
dependencies:
  - "SC-5.80"
parent_task_id: SC-8
priority: P1
paths_owned:
  - "frontend/src/components/TableColumns.tsx"
  - "frontend/src/lib/tableColumns.ts"
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs:
  - ".claude/rules/frontend.md"
  - ".claude/rules/extraction.md"
---

> **One-liner**: When a holdings table was not read, a person says once what each column holds and the app reads it.

## Description

### Context

SC-5.80 reads a table with columns a person named, but had no screen. A statement with a missed table showed "Values read".

### User Flow Impact

The document says "Needs a check" and holdings may be missing. One button opens the table with its columns numbered and the app's guess for each. "Read the table" shows how many holdings were read and how many to check. The choice can be undone, or changed later on the same row.

### Performance / Efficiency Impact

One more pass over the pages when the firm has named columns before.

### Proposed Approach

1. `profile.named_tables`: pages read with named columns, so a wrong choice can be found again.
2. `UnreadTables` on the document's row, with one dialog. Same layout on phone and computer.

### Risks & Follow-ups

A page marked as unread by mistake cannot be dismissed. Two columns joined into one cannot be split on this screen. Documents read before SC-5.80 show the line only after they are read again.

## Acceptance Criteria

- [x] #1 A statement with an unread holdings table says so and asks for a check.
- [x] #2 Naming the columns reads the rows, and the result says how many to check (e2e at 390 px).
- [x] #3 The choice can be undone and changed; a viewer sees the line without the button.

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-8eaxm0 | 8659271b | 2026-12-25 | Dialog, document line, pages read with named columns |
