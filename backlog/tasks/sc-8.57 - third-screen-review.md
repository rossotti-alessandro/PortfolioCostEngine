---
id: SC-8.57
title: Third screen review: Swiss dates, one count, readable hidden costs
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "unknown"
progress: 5
branch: "claude/sc-8.57-third-screen-review"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 22:50"
labels:
  - frontend
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/components/ui.tsx
  - frontend/src/components/Shell.tsx
  - frontend/src/components/Trace.tsx
  - frontend/src/components/Erasure.tsx
  - frontend/src/pages/Compare.tsx
  - frontend/src/pages/Costs.tsx
  - frontend/src/pages/Documents.tsx
  - frontend/src/pages/Pipeline.tsx
  - frontend/src/pages/Prospects.tsx
  - frontend/src/pages/Review.tsx
  - frontend/src/pages/crm/**
  - frontend/src/lib/it.ts
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: Fix what the third blind review confirmed on clients, documents, costs and compare.

## Description

### Context
Third round, 24 Dec, main 81841ef: 37 same screens 2.67, 2.96, 3.06 of 4, no blocker.

### Proposed Approach
Small fixes of confirmed findings.

## Acceptance Criteria

- [ ] #1 Dates show and accept dd.mm.yyyy in any browser (tested)
- [ ] #2 The banner and the panel count important points the same way
- [ ] #3 Hidden costs open full width
- [ ] #4 The Documents step has no tick while documents are open

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
