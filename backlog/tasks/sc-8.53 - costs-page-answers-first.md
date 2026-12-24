---
id: SC-8.53
title: Costs page shows what the client pays first
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 5
branch: "claude/sc-8.53-costs-page-answers-first"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 21:24"
labels:
  - frontend
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/pages/Costs.tsx
  - frontend/src/pages/Compare.tsx
  - frontend/src/components/Trace.tsx
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: Total, then its parts, then the open work. An unknown layer never reads CHF 0.

## Description

### Context
The 24 Dec screen review (every screen, EN/IT, desktop and phone, judged by a model and checked in the pictures) found these problems. Pictures and findings: /mnt/project-files/ui-review-2026-12-24.

### Proposed Approach
Reorder the page, reuse layerCell for the layer table, name the cost type on proposal lines.

## Acceptance Criteria

- [ ] #1 An unknown layer shows Not determined, not CHF 0, on every width
- [ ] #2 Cost by layer comes right after the total
- [ ] #3 Each proposal line says which cost it is
- [ ] #4 Trace rows are readable on a phone
- [ ] #5 No generated English text in Italian

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
