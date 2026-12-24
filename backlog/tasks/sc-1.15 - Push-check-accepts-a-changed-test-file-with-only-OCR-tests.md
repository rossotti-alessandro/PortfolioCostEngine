---
id: SC-1.15
title: Push check accepts a changed test file with only OCR tests
status: "Done"
assignee: []
owner: "Speed up how Claude Code works"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-1bivoa"
pr: ""
created_date: "2026-12-24 21:56"
updated_date: "2026-12-24 21:59"
labels:
  - infra
dependencies: []
parent_task_id: SC-1
priority: P1
paths_owned:
  - "scripts/local-gate.sh"
spec_ref: docs/WORKFLOW.md
rule_refs: [".claude/rules/testing.md"]
---

> **One-liner**: A push that changes only OCR-marked test files is refused although nothing failed.

## Description

### Context

`local-gate.sh --fast` leaves out OCR and Docling tests. When a changed file holds nothing else
(`tests/test_api.py`), pytest selects no test and exits with 5, which the gate read as a failure.

### User Flow Impact

None in the app.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

Treat pytest exit code 5 (no tests selected) as a pass in the fast check only; CI runs those tests.

### Risks & Follow-ups

None.

## Acceptance Criteria

- [x] #1 The fast check passes when only `tests/test_api.py` changed
- [x] #2 It still fails when a selected test in a changed file fails

## Implementation Notes

## Outcome

- **Status**: completed
- Tried both ways: only `tests/test_api.py` changed, step passes; a planted failing test, step fails.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-1bivoa | da7953d3 | 2026-12-24 | accept pytest exit code 5 in the fast check |
