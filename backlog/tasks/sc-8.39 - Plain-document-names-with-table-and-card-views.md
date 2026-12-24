---
id: SC-8.39
title: Plain document names with table and card views
status: "Done"
assignee: []
owner: "Make FeeLens state of the art and review-ready"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-kg81p2"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/188"
created_date: "2026-12-24 02:24"
updated_date: "2026-12-24 11:32"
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

- [x] #1 Every document in the synthetic demo gets a name with bank or product and type; documents that would share a name are numbered.
- [x] #2 The original file name is still visible in the details, and an unreadable document falls back to it.
- [x] #3 Table and card views show the same documents, the choice survives a reload, and no page scrolls sideways at 390 px.

## Implementation Notes

Name parts come from the server (`doc_names.py`), the sentence is built and translated in `docName()`. `useView()` keeps the choice per screen; phones always get cards. The original file name is the tooltip, and is in the details. Also touched: `types.ts`, `trail.ts`, the pages that print a document name, five browser specs that looked for file names.

## Outcome

- **Status**: complete
- Documents read as "Bank Alpha: Statement of assets" on every screen; repeats are numbered; Documents and Cost reviews have a table and a card view.
- Backend tests, 38 unit tests, build and all browser specs pass.

## Issues Encountered

Browser tests looked rows up by file name and by table row on a phone; they now use the tooltip and the card.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-kg81p2 | 9ee0c75 | 2026-12-24 | feat(ui): plain document names, table and card views (SC-8.39) |
| claude/project-thread-kg81p2 | cf38dcb | 2026-12-24 | fix(ui): strict build after the document name change (SC-8.39) |
| claude/project-thread-kg81p2 | f4e6051 | 2026-12-24 | test(ui): browser tests follow plain names and phone cards (SC-8.39) |
| claude/project-thread-kg81p2 | 1714954 | 2026-12-24 | test(ui): trace, request and score tests use plain names (SC-8.39) |
