---
id: SC-8.54
title: Second screen review: compare table, short lists, one Italian voice
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "unknown"
progress: 5
branch: "claude/sc-8.54-second-screen-review"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 22:16"
labels:
  - frontend
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/pages/Compare.tsx
  - frontend/src/pages/Costs.tsx
  - frontend/src/pages/Documents.tsx
  - frontend/src/pages/Review.tsx
  - frontend/src/pages/crm/**
  - frontend/src/components/SourceCrop.tsx
  - frontend/src/components/Erasure.tsx
  - frontend/src/lib/it.ts
  - frontend/tests/e2e/screens.spec.ts
  - backend/src/pce/finance/tariff.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: Fix what four blind reviewers still found on clients, documents, costs and compare.

## Description

### Context
Second round, 24 Dec, main a2bc9bc: the same 37 screens went from 2.67 to 2.96 of 4. One blocker: the Difference column of Compare is cut at 1440 px.

### Proposed Approach
Fit the table, fold long lists, put the next action first on a phone, address the reader one way in Italian.

## Acceptance Criteria

- [ ] #1 No amount is cut at 1440 px or 390 px on Compare and Funnel (tested)
- [ ] #2 Proposal lines and inputs start folded
- [ ] #3 Italian says tu everywhere (tested)
- [ ] #4 The recorder photographs the tour, every settings section and an answer

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
