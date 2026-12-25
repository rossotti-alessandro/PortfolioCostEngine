---
id: SC-8.58
title: Approve a score or send it back
status: "In Progress"
assignee: []
owner: "Connect a production database"
model: "claude-opus-5-6"
progress: 5
branch: "claude/project-thread-a5qg9t"
pr: ""
created_date: "2026-12-25 00:05"
updated_date: "2026-12-25 00:14"
labels:
  - "backend"
dependencies: []
parent_task_id: SC-8
priority: P1
paths_owned:
  - "backend/src/pce/score_review.py"
  - "frontend/src/components/ScoreReview.tsx"
spec_ref: docs/app/SECURITY.md
rule_refs:
  - ".claude/rules/privacy.md"
---

> **One-liner**: A senior reviews a client's score: approve it, or send it back to the analyst with a reason.

## Description

### Context

A senior could only approve. A wrong score went back by e-mail, and nothing recorded which score or cost had been approved.

### User Flow Impact

Report page: the Approval card shows the score, a reason field and two buttons. The reason shows on every page of the client, and the list has a "Sent back" status, until someone works on it.

### Performance / Efficiency Impact

One small query per analysis, only after a send-back. No change to the cached client list.

### Proposed Approach

`approval` gains decision, score, band, verdict and known cost (migration 0006). `pce/score_review.py` records and reads decisions; the approve route takes `decision`.

### Risks & Follow-ups

Approving a score that still has open points now needs a reason. The recorded scores feed the calibration in SC-7.26.

## Acceptance Criteria

- [x] #1 Only a senior decides; another firm gets 404
- [x] #2 Sending back needs a reason; so does approving a score that is not ready
- [x] #3 The state "sent back" ends with the first work on the client, not by looking
- [x] #4 A send-back after an approval cancels the approval
- [x] #5 An undetermined cost is recorded as unknown, not zero
- [x] #6 EN and IT; works at 390 px

## Implementation Notes

## Outcome

- **Status**: completed
- Migration 0006, score_review.py, Report card, banner, list status, API and browser tests

## Issues Encountered

None open.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-a5qg9t | HASH | 2026-12-25 | Story work |
