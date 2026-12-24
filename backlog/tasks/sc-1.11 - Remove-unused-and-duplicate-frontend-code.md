---
id: SC-1.11
title: Remove unused and duplicate frontend code
status: "Done"
assignee: []
owner: "Clean up FeeLens code base"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-vaop01"
pr: ""
created_date: "2026-12-24 21:30"
updated_date: "2026-12-24 21:56"
labels:
  - frontend
dependencies: ["SC-11.29"]
parent_task_id: SC-1
priority: P2
paths_owned:
  - frontend/src/pages/Login.tsx
  - frontend/src/components/{EvidenceViewer,Expert,SourceCrop,Trace,ui}.tsx
  - frontend/src/lib/{api,format,it,photos}.ts
spec_ref: .claude/rules/frontend.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: The four sign-in forms share their parts, a PDF page is drawn by one function, and 29 Italian texts no screen shows are gone; the screens look and work as before.

## Description

### Context
Code review of 2026-12-24 (knip, jscpd, reading): the same page frame, code field and error line written in four sign-in
forms, the PDF drawing code written twice, 9 needless exports, 29 dead translations.

### User Flow Impact
None. The recovery-code link at sign-in no longer sits inside the field's label, so a screen reader reads the label alone.
The first code field at sign-up now also checks for 6 digits, like the other two.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
`TextField`, `CodeField`, `Submit`, `Screen` and `useSignedIn` in Login.tsx; `drawPage` in EvidenceViewer.tsx.

### Risks & Follow-ups
Every deleted translation was searched for in the frontend, the backend and the taxonomy.

## Acceptance Criteria

- [x] #1 The sign-in, evidence and photo browser tests pass unchanged.
- [x] #2 No screen text loses its Italian version (i18n test).

## Implementation Notes

## Outcome

- **Status**: completed
- Same screens, less code: 29 unused Italian texts and 9 needless exports removed.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-vaop01 | cb33d00 | 2026-12-24 | Shared sign-in form parts, one page drawing, dead texts removed |
