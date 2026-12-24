---
id: SC-5.71
title: Optional local fee checker in the app
status: "In Progress"
assignee: []
owner: "Build configurable agentic pipeline and benchmarks"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-fdbkla"
pr: ""
created_date: "2026-12-24 22:20"
updated_date: "2026-12-24 22:19"
labels:
  - extraction
dependencies: [SC-17.31]
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/fee_check.py
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/evaluation/factory/agents.py
  - backend/src/pce/system_status.py
  - backend/tests/test_fee_check.py
  - docs/research/MODEL_FACTORY.md
  - docs/design/SYSTEM_DESIGN.md
  - frontend/src/lib/**
  - frontend/src/pages/settings/ServerSection.tsx
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/privacy.md"]
---

> **One-liner**: A small model on the firm's own server asks "is this a fee?" about figures that would pass
> unchecked, so fewer balances and prices slip through on client reports.

## Description

### Context
On 72 public pages the check lifts right figures among those left unchecked from 61.1% to 88.3% (SC-17.31). It
exists only in the benchmark.

### User Flow Impact
Off by default. When on, a doubted figure asks for a person and says why; Settings shows the checker.

### Performance / Efficiency Impact
About 27 s a page on 4 CPU cores, capped at 300 s a document.

### Proposed Approach
Move the tested question from the benchmark into `extraction/fee_check.py`, call it after `trust.apply`.

### Risks & Follow-ups
A person still checks every figure on client statements. The gain is confirmed on set h18 when it is ready.

## Acceptance Criteria

- [ ] #1 off by default; a hosted model is refused unless ADR 0004's switch is on
- [ ] #2 it only sends figures to a person; values and labels never change
- [ ] #3 a dead server or a spent time limit changes nothing and is named in a warning (EN and IT)
- [ ] #4 the benchmark and the app send the same question

## Implementation Notes

## Outcome

- **Status**: not started

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
