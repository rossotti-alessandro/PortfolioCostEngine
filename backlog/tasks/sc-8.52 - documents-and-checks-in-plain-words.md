---
id: SC-8.52
title: Documents and value checks in plain words, value first on a phone
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-8.52-documents-and-checks-in-plain-words"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 21:24"
labels:
  - frontend
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - frontend/src/pages/Documents.tsx
  - frontend/src/pages/Pipeline.tsx
  - frontend/src/pages/Review.tsx
  - frontend/src/pages/review/
  - frontend/src/components/ManualEntry.tsx
spec_ref: docs/design/DESIGN_SYSTEM.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: The analyst sees what is left to do and why, without internal words.

## Description

### Context
The 24 Dec screen review (every screen, EN/IT, desktop and phone, judged by a model and checked in the pictures) found these problems. Pictures and findings: /mnt/project-files/ui-review-2026-12-24.

### Proposed Approach
Translate review reasons, one honest status per document, fold the technical log, reorder the phone view.

## Acceptance Criteria

- [x] #1 Review reasons are plain sentences in both languages
- [x] #2 A document with open values is not called Ready
- [x] #3 On a phone the value and its buttons come before the full page
- [x] #4 The dialog buttons are never cut
- [x] #5 The reading log is folded and shows no timings

## Implementation Notes

## Outcome

Every reading doubt in plain EN/IT words, value before the page on a phone, no timings on the document page, 'Values read' instead of 'Ready', consistent Italian terms for custody, brokerage and booking entity.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-8.52-documents-and-checks-in-plain-words | 359ba11 | 2026-12-24 | see Outcome |
