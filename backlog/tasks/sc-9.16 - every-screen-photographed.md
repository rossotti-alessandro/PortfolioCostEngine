---
id: SC-9.16
title: Every screen photographed for the UI review
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-9.16-every-screen-photographed"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 21:24"
labels:
  - frontend
dependencies: []
parent_task_id: SC-9
priority: P1
paths_owned:
  - frontend/tests/e2e/screens.spec.ts
  - docs/research/QA_JUDGE.md
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: One command photographs every screen, menu and dialog in EN/IT on desktop and phone.

## Description

### Context
The QA tester covers the review steps only; library, team, activity, clients and first use were never judged.

### Proposed Approach
A Playwright recorder skipped without PCE_SCREENS=1, plus the reviewer's brief in the docs.

## Acceptance Criteria

- [x] #1 All routes and main dialogs are recorded in four configurations
- [x] #2 Script proof per screen: sideways scroll, small targets, cut text
- [x] #3 It never runs in the normal suite

## Implementation Notes

## Outcome

Recorder photographs every page and dialog in four configurations; reviewer brief documented. First run: 60 findings, 2 blockers, both real.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-9.16-every-screen-photographed | 00022d0 | 2026-12-24 | see Outcome |
