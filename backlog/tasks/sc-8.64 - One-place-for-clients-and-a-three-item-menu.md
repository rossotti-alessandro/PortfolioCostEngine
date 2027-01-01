---
id: SC-8.64
title: One place for clients and a three-item menu
status: "Done"
assignee: []
owner: "Simplify the whole FeeLens UI"
model: "claude-opus-5-6"
progress: 100
branch: "claude/project-thread-c7hv8h"
pr: ""
created_date: "2027-01-01 20:10"
updated_date: "2027-01-01 20:33"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/**
  - docs/design/DESIGN_SYSTEM.md
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/frontend.md"]
---

> **One-liner**: Clients and their cost reviews live in one place, and the menu holds three places instead of six.

## Description

### Context
The same people are listed under Clients & pipeline and under Cost reviews, each with its own "new" button and form; the client form asks nine questions; the menu mixes daily places with administration.

### User Flow Impact
Menu: Clients, Library, Settings. One "New client" form with two fields, the rest optional. The client record is one next step, the figures, then history.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. Cost reviews becomes a tab of Clients. 2. Team and Activity move into Settings. 3. One new-client form. 4. Shorter board and client record.

### Risks & Follow-ups
No figure, total or wording of a caveat changes; only where it is shown.

## Acceptance Criteria

- [x] #1 A new client reaches the upload page from one form with two required fields (browser test)
- [x] #2 Every page reachable before is still reachable for each role (role tests)

## Implementation Notes

## Outcome

- **Status**: completed
- The code of a review is set by the app (`CRM-<client>`), no longer asked. Starting stage follows the button: documents received, or lead.
- Checked 1 Jan 2027 on the SYNTHETIC demo: 86 browser tests passed (roles, a11y, phone, tablet), 7 skipped.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-c7hv8h | 12c5569d | 2027-01-01 | UI and tests |
