---
id: SC-9.17
title: Three tests that fail now and then, and the two app faults behind them
status: "Done"
assignee: []
owner: "Perfect phone scan to final report"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-8eaxm0"
pr: ""
created_date: "2027-01-02 03:00"
updated_date: "2027-01-02 02:34"
labels:
  - "backend"
  - "frontend"
  - "testing"
dependencies: []
parent_task_id: SC-9
priority: P1
paths_owned:
  - "frontend/src/components/ScanDialog.tsx"
  - "frontend/src/components/ScanPage.tsx"
  - "frontend/tests/e2e/scan.spec.ts"
  - "backend/tests/test_erasure.py"
  - "backend/tests/test_subject_rights.py"
spec_ref: docs/app/SECURITY.md
rule_refs:
  - ".claude/rules/privacy.md"
  - ".claude/rules/frontend.md"
---

> **One-liner**: Fix the cause of three unstable tests, without retries or longer waits.

## Description

### Context

`scan.spec.ts` failed on `main` on 26 Dec and 1 Jan, `test_subject_rights.py` on 2 Jan, `test_erasure.py` once locally.

### User Flow Impact

- **Scan, app fault:** the corner handles could be dragged before the photo was on screen. The box was still flat, so a small drag cut most of the page away. During a retake the buttons still worked on the old photo.
- **Restore after a deletion, app fault:** SQLite gives the id of a deleted row out again, and creation times were kept to the second. A client or document added in the same second as the deleted one, with its id, would be deleted by a restore.
- **Erase a document, test only:** the test took the last log entry without sorting. PostgreSQL returns rows in any order. The app itself sorts.

### Performance / Efficiency Impact

None.

### Proposed Approach

1. Show the corner handles once the photo has loaded; page buttons wait while a new photo is prepared.
2. Keep the creation time of clients and documents to the microsecond. Same column, 32 characters.
3. Sort the log by id in the tests.

### Risks & Follow-ups

Rows made before this change keep their time to the second.

## Acceptance Criteria

- [x] #1 With a photo that loads late, the edges end where the person put them (e2e).
- [x] #2 A client added right after a deletion, with the same id, survives a restore (test).
- [x] #3 No test reads the last log entry without sorting.

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

The scan test only looked wrong at its last step: a drag 40 to 80 ms before the photo showed passed the drag check, then cut the page.
With the old screen and a 50 ms delay the test fails exactly as in CI.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-8eaxm0 | 192d2c16 | 2027-01-02 | Scan handles, exact creation times, sorted log in tests |
