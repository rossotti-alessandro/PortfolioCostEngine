---
id: SC-8.47
title: Team and activity log with clear actions and readable entries
status: "Done"
assignee: []
owner: "Improve admin dashboards and settings"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-6dwvrc"
pr: ""
created_date: "2026-12-24 21:00"
updated_date: "2026-12-24 21:29"
labels:
  - "ui"
  - "security"
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "backend/src/pce/admin.py"
  - "backend/src/pce/audit.py"
  - "backend/tests/test_rbac.py"
  - "backend/tests/test_audit.py"
  - "frontend/src/pages/Admin.tsx"
  - "frontend/src/pages/Activity.tsx"
  - "frontend/src/lib/api.ts"
  - "frontend/src/lib/it.ts"
  - "frontend/tests/e2e/**"
spec_ref: docs/app/SECURITY.md
rule_refs:
  - ".claude/rules/frontend.md"
  - ".claude/rules/privacy.md"
---

> **One-liner**: An admin sees who signs in and how safely, acts with named buttons, and reads the activity log in plain words.

## Description

### Context

Team shows four bare icons per person; a click on the key resets a password at once, without a question.
Last sign-in and two-step state are not shown. The log prints file hashes, session ids and US dates, and the
person filter needs an exact username.

### User Flow Impact

- Each person shows last sign-in and two-step state; actions are in a named menu; reset and deactivate ask first.
- The log groups entries by day, uses plain words, offers people as a list and downloads as CSV.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. `GET /api/admin/users` adds `last_sign_in` and `mfa`.
2. Activity: day groups, detail in words, CSV of the filtered entries.

### Risks & Follow-ups

The CSV is built from entries the reader may already see; each download is logged.

## Acceptance Criteria

- [x] #1 Reset password and deactivate ask for confirmation and say what is lost
- [x] #2 Last sign-in and two-step state are shown and stay within the admin's own firm
- [x] #3 No hash or session id on screen; every action known to the server has a label in English and Italian
- [x] #4 CSV export holds the filtered entries and is logged

## Implementation Notes

## Outcome

- **Status**: completed
- `test_audit.py`, `test_mfa.py` (own firm only, download logged), `activity.test.ts` (every server action labelled in both languages), `activity.spec.ts`, `rbac.spec.ts`.

## Issues Encountered

None open.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-6dwvrc | 403c19d | 2026-12-24 | Story work |
