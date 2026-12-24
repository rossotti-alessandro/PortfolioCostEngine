---
id: SC-8.51
title: Clients, contacts and funnel read well on a phone and in Italian
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 5
branch: "claude/sc-8.51-clients-screens-on-a-phone"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 21:24"
labels:
  - frontend
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/pages/crm/
  - frontend/src/components/ui.tsx
  - frontend/src/lib/it.ts
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: Nothing cut on a phone, no English in Italian, Swiss dates, honest empty states.

## Description

### Context
The 24 Dec screen review (every screen, EN/IT, desktop and phone, judged by a model and checked in the pictures) found these problems. Pictures and findings: /mnt/project-files/ui-review-2026-12-24.

### Proposed Approach
Reuse the board's list on phones, translate the server labels, use lib/format day().

## Acceptance Criteria

- [ ] #1 Contacts on a phone show whole amounts, next action and stage
- [ ] #2 Funnel tables and bars fit the phone without sideways scroll
- [ ] #3 No English label in the Italian contact form, list and dialogs
- [ ] #4 Dates read dd.mm.yyyy in lists
- [ ] #5 An empty book says No contacts yet on all three tabs
- [ ] #6 Info buttons are at least 24 px

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
