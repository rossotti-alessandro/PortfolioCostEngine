---
id: SC-8.39
title: Plain document names with table and card views
status: "In Progress"
assignee: []
owner: "Make FeeLens state of the art and review-ready"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-kg81p2"
pr: ""
created_date: "2026-12-24 02:24"
updated_date: "2026-12-24 02:25"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - backend/src/pce/doc_names.py
  - backend/tests/test_doc_names.py
  - frontend/src/pages/Documents.tsx
  - frontend/src/pages/Prospects.tsx
  - frontend/src/lib/docName.ts
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: documents read as "Bank Alpha: Price schedule" instead of a cut-off file name, and Documents and Cost reviews can be read as a table or as cards.

## Description

### Context
The Documents list, the review switcher and the review points show raw file names (`alpha_statement_of_ass…`), cut off on most screens, with the same type and bank repeated in two more columns. Ale (24 Dec 2026) asked for the simplest possible names and for table and card views.

### User Flow Impact
Every document has one readable name everywhere. The original file name stays in the row details and the tooltip. A Table / Cards switch is remembered per browser.

### Performance / Efficiency Impact
No measurable impact: the new fields are derived from data the request already loads.

### Proposed Approach
1. `doc_names.py`: name parts (who, type, copy number) from type, institution, ISIN and holdings.
2. `docName()` in the frontend joins and translates the parts.
3. `ViewSwitch` in `ui.tsx`, used by Documents and Cost reviews.

### Risks & Follow-ups
Names are derived, never stored, so a corrected type renames the document. Files and log entries keep the original name.

## Acceptance Criteria

- [ ] #1 Every document in the synthetic demo gets a name with bank or product and type; documents that would share a name are numbered.
- [ ] #2 The original file name is still visible in the details, and an unreadable document falls back to it.
- [ ] #3 Table and card views show the same documents, the choice survives a reload, and no page scrolls sideways at 390 px.

## Implementation Notes

## Outcome

- **Status**: partial

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
