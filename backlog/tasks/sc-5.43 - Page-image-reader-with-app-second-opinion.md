---
id: SC-5.43
title: Optional page-image reader with the app as second opinion
status: "To Do"
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-17 13:10"
updated_date: "2026-12-17 13:10"
labels:
  - extraction
  - privacy
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/vision_reader.py
  - backend/tests/unit/test_vision_reader.py
spec_ref: docs/research/LABELLING.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/privacy.md", "docs/adr/0004-privacy-local-first.md"]
---

> **One-liner**: A vision model reads each fee page image and lists every fee figure with its context path;
> each figure is pinned to a printed number, the app is the second opinion, disagreements go to review.

## Description

### Context
SC-17.20 (LAB, 37 held-out public pages, 569 figures): Fable 5.2 reading page images found 98.4% (95% CI
96.6-99.7), Opus 5.5 92.1%, app 63.6%; 0 figures shown as sure were wrong for both models (app 21 of 405).
With the app as second opinion: 98.9%.

### Blocker (rule 9: privacy / external calls)
A hosted model receives page images of client documents. Needs Ale's and Safe Capital's recorded decision
under ADR 0004 (`PCE_ALLOW_EXTERNAL_AI`, provider, region, retention, redaction of names/IBANs before sending).
Until then: public pages only, or a local vision model when one reaches the same level.

### Proposed Approach
Reuse `pce.evaluation.labelling.hosted` logic: answers -> `steps.pin_answers` -> sure only when pinned once
-> app second opinion -> review queue. Off by default.

## Acceptance Criteria

- [ ] #1 Off unless the organisation's recorded decision enables it; a test proves no call is made by default.
- [ ] #2 Held-out gold: found >= 98%, sure-but-wrong 0, seconds and tokens per page reported.

## Implementation Notes

## Outcome

## Branch & Commits
