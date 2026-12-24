---
id: SC-8.50
title: Contacts, funnel and documents fit a phone, with Swiss dates
status: To Do
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-24 23:00"
updated_date: "2026-12-24 23:00"
labels:
  - "ui"
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "frontend/src/pages/crm/**"
  - "frontend/src/pages/Documents.tsx"
  - "frontend/src/components/DecisionTrail.tsx"
  - "frontend/src/components/ui.tsx"
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs:
  - ".claude/rules/frontend.md"
---

> **One-liner**: On a phone the contacts are a readable list, filters take half the screen they did, and every date reads 24.12.2026.

## Description

### Context

On a phone the contacts table was cut off at the third column, the funnel filters filled the first screen, and
documents were cards inside a card. Dates were printed as 2026-11-05 and client types in English in the Italian
view.

### User Flow Impact

- Contacts on a phone: name, stage, assets, owner, next action, one tap opens the contact.
- Dates in the Swiss form in clients, contact history, documents and decision trail.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

Reuse `day`, `dateTime` and the phone switch of `useView` (`usePhone`).

### Risks & Follow-ups

None.

## Acceptance Criteria

- [x] #1 No clipped column at 390 px on contacts, funnel and documents
- [x] #2 Dates and client types follow the language of the screen

## Implementation Notes

## Outcome

- **Status**: open

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
