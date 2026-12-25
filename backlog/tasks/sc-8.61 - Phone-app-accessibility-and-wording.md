---
id: SC-8.61
title: Installable phone app, WCAG 2.2 AA and one voice in every text
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "unknown"
progress: 5
branch: "claude/sc-8.61-phone-app-a11y-wording"
pr: ""
created_date: "2026-12-25 03:50"
updated_date: "2026-12-25 03:47"
labels:
  - ui
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/**
  - backend/src/pce/serve.py
  - docs/research/QA_JUDGE.md
  - docs/design/DESIGN_SYSTEM.md
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: The app installs on a phone, passes an outside accessibility standard on every screen, and says each thing one way in both languages.

## Description

### Context
Ale, 25 Dec 2026: is the UI as professional and complete as possible, as a web app and a mobile app, with proper wording? No manifest, one page title for all screens, no check against an outside standard.

### Proposed Approach
Manifest and icons, an axe-core test over all screens, touch rules, a wording pass, a fourth blind review.

## Acceptance Criteria

- [ ] #1 The app installs from a phone browser with its own name and icon, and keeps no client data offline
- [ ] #2 axe-core finds no WCAG 2.2 A or AA fault on the main screens, desktop and phone, and a test keeps it so
- [ ] #3 Every page has its own title; touch targets are 44 px on a phone and fields do not zoom the page
- [ ] #4 One word for each thing, in English and Italian, with a test
- [ ] #5 The recorder covers the scan pages, the roles and the score approval; a blind review compares the scores

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
