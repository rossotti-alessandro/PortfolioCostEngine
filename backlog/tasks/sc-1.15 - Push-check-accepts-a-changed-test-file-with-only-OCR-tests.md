---
id: SC-1.15
title: Push check accepts a changed test file with only OCR tests
status: "In Progress"
assignee: []
owner: "Speed up how Claude Code works"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-1bivoa"
pr: ""
created_date: "2026-12-24 21:56"
updated_date: "2026-12-24 21:56"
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

- [ ] #1 The fast check passes when only `tests/test_api.py` changed
- [ ] #2 It still fails when a selected test in a changed file fails

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
