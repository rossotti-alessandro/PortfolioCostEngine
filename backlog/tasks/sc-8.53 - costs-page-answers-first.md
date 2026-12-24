---
id: SC-8.53
title: Costs page shows what the client pays first
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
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

- [x] #1 An unknown layer shows Not determined, not CHF 0, on every width
- [x] #2 Cost by layer comes right after the total
- [x] #3 Each proposal line says which cost it is
- [x] #4 Trace rows are readable on a phone
- [x] #5 No generated English text in Italian

## Implementation Notes

## Outcome

No CHF 0 for an undetermined layer on a phone, cost by layer and ledger right after the total, task lists folded, proposal lines name the cost type, chart legend explained, generated names translated.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.53-costs-page-answers-first | af867f3 | 2026-12-24 | see Outcome |
