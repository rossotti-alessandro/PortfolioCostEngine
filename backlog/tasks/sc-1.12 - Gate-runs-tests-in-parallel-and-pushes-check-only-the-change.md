---
id: SC-1.12
title: Gate runs tests in parallel and pushes check only the change
status: "Done"
assignee: []
owner: "Speed up how Claude Code works"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-1bivoa"
pr: ""
created_date: "2026-12-24 21:30"
updated_date: "2026-12-24 21:31"
labels:
  - infra
dependencies: []
parent_task_id: SC-1
priority: P1
paths_owned:
  - "scripts/local-gate.sh"
  - "scripts/bootstrap.sh"
  - ".github/workflows/ci.yml"
  - ".githooks/pre-push"
  - "backend/pyproject.toml"
  - "backend/uv.lock"
  - "backend/tests/conftest.py"
spec_ref: docs/WORKFLOW.md
rule_refs: [".claude/rules/testing.md"]
---

> **One-liner**: Every code push waits about four minutes for the whole backend suite, then CI runs it
> again; run tests in parallel and let a push check only what changed.

## Description

### Context

Measured 2026-12-24: backend tests 287 s on 4 CPUs, one at a time. The pre-push hook ran nearly all of
them on every push, and CI ran backend and browser tests one after the other (5.5 to 8 min per run).

### User Flow Impact

None in the app. Fixes reach main sooner.

### Performance / Efficiency Impact

See Outcome for before and after.

### Proposed Approach

1. pytest-xdist (MIT, dev only), whole files per worker, one OCR thread per worker
2. `--fast` (pre-push): lint, types, frontend unit tests, and only the backend test files the branch changed
3. CI: backend and frontend as two jobs at the same time, same script
4. PRs that change only `backlog/`, `docs/` or Markdown skip the test steps

### Risks & Follow-ups

A push can carry a backend regression until CI reports it. Merging still needs the full gate.

## Acceptance Criteria

- [x] #1 The full backend suite passes in parallel, with the same number of tests as before
- [x] #2 A merge is still impossible to call green without every test: CI runs the full gate on code PRs and on main

## Implementation Notes

## Outcome

- **Status**: completed
- Backend suite, 4 CPUs: 287 s one at a time, 133 s in parallel; every test passes (1,162 passed, 6 skipped).
- Pre-push check: about 4 min before, 6 s now.
- CI: 5.5 to 8 min before (backend, then browser tests); after: see the PR's own run.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-1bivoa | 66adef3c | 2026-12-24 | parallel tests, light pre-push check, two CI jobs |
