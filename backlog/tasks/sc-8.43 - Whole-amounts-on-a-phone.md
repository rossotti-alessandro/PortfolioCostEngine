---
id: SC-8.43
title: Whole amounts on a phone
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-8.43-phone-amounts"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/214"
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 20:44"
labels:
  - ux
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/pages/Costs.tsx
  - frontend/src/pages/Compare.tsx
  - frontend/src/pages/Documents.tsx
  - frontend/tests/e2e/responsive.spec.ts
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: on a 390 px phone every amount in the cost and comparison tables is readable without scrolling sideways.

## Description

### Context
QA judge run of 2026-12-24 at 390 px: the cost ledger shows CHF 63' instead of CHF 63'874, the comparison cuts the difference column, the proposal lines hide their amounts, the layer chart draws five equal slivers, and the upload list hides the name of the one file that needs a check.

### Proposed Approach
CSS only: secondary columns hide under 640 px, the difference moves under the layer name, names wrap. The layer card opens as a table on a phone.

## Acceptance Criteria

- [x] #1 No table on Costs or Compare is wider than its card at 390 px
- [x] #2 Every upload row shows its file name
- [x] #3 Browser test at 390 px

## Implementation Notes

## Outcome

Bank, evidence and rate columns hide under 640 px, the difference sits under the layer name, the layer card opens as a table, upload rows wrap. A browser test opens every fold at 390 px and measures each table.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.43-phone-amounts | e11a00e | 2026-12-24 | see Outcome |
