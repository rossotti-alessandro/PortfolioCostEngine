---
id: SC-8.61
title: Installable phone app, WCAG 2.2 AA and one voice in every text
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "unknown"
progress: 100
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

- [x] #1 The app installs from a phone browser with its own name and icon, and keeps no client data offline
- [x] #2 axe-core finds no WCAG 2.2 A or AA fault on the main screens, desktop and phone, and a test keeps it so
- [x] #3 Every page has its own title; touch targets are 44 px on a phone and fields do not zoom the page
- [x] #4 One word for each thing, in English and Italian, with a test
- [x] #5 The recorder covers the scan pages, the roles and the score approval; a blind review compares the scores

## Implementation Notes

## Outcome

Installable web app (manifest, icons, no service worker), WCAG 2.2 AA clean on 23 pages desktop and phone with a test, 44 px touch controls, about 310 texts rewritten in EN and IT with a glossary (DESIGN_SYSTEM.md § 11). Blind review: 3.07 to 3.24 of 4 on the same 45 screens; about 40 findings fixed after it. Not tried on a real iPhone.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.61-phone-app-a11y-wording | 134f56c5 | 2026-12-25 | see Outcome |
