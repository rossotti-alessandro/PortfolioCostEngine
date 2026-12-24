---
id: SC-1.13
title: Shorter agent rules, self-merge, and the board written by CI
status: "Done"
assignee: []
owner: "Speed up how Claude Code works"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-1bivoa"
pr: ""
created_date: "2026-12-24 21:35"
updated_date: "2026-12-24 21:39"
labels:
  - infra
  - docs
dependencies:
  - SC-1.12
parent_task_id: SC-1
priority: P1
paths_owned:
  - "CLAUDE.md"
  - "AGENTS.md"
  - ".claude/rules/**"
  - "docs/WORKFLOW.md"
  - ".github/**"
spec_ref: docs/adr/0005-multi-agent-protocol.md
rule_refs: [".claude/rules/task-lifecycle.md"]
---

> **One-liner**: Rules every agent loads get shorter and true again, agents merge their own green PRs, and
> nobody maintains the board by hand.

## Description

### Context

Ale, 2026-12-24: update the rules, merge without asking, ask as little as possible. Replaces PR #54
(SC-1.7, 14 Nov), whose useful parts are carried over. HANDOFF.md dated from 11 Nov and was wrong on most points.

### User Flow Impact

None in the app.

### Performance / Efficiency Impact

Always-loaded rules shrink from 12.9 KB to about 8 KB. No board PRs and no board conflicts.

### Proposed Approach

1. Rule 9: self-merge, with a short list of what still needs Ale
2. "Work fast" section: read little, test little and often, never wait for CI
3. Rules that no longer matched the code corrected (statuses, FX, scan reader, API types, test tiers)
4. Accuracy evidence and held-out rules for every reading change; deck rules
5. `board.yml` writes BOARD.md on main; HANDOFF.md removed

### Risks & Follow-ups

The stale-claim report of SC-1.4 is not covered here.

## Acceptance Criteria

- [x] #1 CLAUDE.md, AGENTS.md and the rules agree with each other and with the code, and every path they name exists
- [x] #2 No product invariant is lost: finance, privacy, synthetic data, licences, no PyMuPDF

## Implementation Notes

## Outcome

- **Status**: completed
- Always-loaded rules: 12.9 KB to 8.1 KB; every path they name checked to exist.
- Full gate green locally on the same tree before the merge with main.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-1bivoa | f3180641 | 2026-12-24 | rules, templates, board workflow |
