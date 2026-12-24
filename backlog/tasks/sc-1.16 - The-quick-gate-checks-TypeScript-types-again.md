---
id: SC-1.16
title: The quick gate checks TypeScript types again
status: "Done"
assignee: []
owner: "Clean up FeeLens code base"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-vaop01"
pr: ""
created_date: "2026-12-24 21:57"
updated_date: "2026-12-24 22:20"
labels:
  - infra
dependencies: []
parent_task_id: SC-1
priority: P2
paths_owned:
  - scripts/local-gate.sh
  - CLAUDE.md
spec_ref: docs/WORKFLOW.md
rule_refs: []
---

> **One-liner**: The pre-push type check looked at no file, so a type error only showed up in the CI build; it now checks the whole frontend.

## Description

### Context
`frontend/tsconfig.json` holds only references, so `tsc --noEmit -p .` checks nothing and always passes. Found on
2026-12-24 when a missing export passed it and broke the build.

### User Flow Impact
None.

### Performance / Efficiency Impact
Quick gate +7 s the first time, less afterwards (build info is cached).

### Proposed Approach
Use the existing `pnpm typecheck` (`tsc -b`) in the gate and in CLAUDE.md.

### Risks & Follow-ups
None: `tsc -b` is clean on main (the full gate runs it through `pnpm build`).

## Acceptance Criteria

- [x] #1 A type error in `frontend/src` fails `local-gate.sh --fast`.
- [x] #2 The gate passes on a clean tree.

## Implementation Notes

## Outcome

- **Status**: completed
- A file with a type error passed the old command and fails the new one.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-vaop01 | 74a0795b | 2026-12-24 | Gate and CLAUDE.md use pnpm typecheck |
