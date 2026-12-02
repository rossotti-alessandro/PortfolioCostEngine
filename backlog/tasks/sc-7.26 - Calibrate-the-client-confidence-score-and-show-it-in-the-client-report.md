---
id: SC-7.26
title: Calibrate the client confidence score and show it in the client report
status: To Do
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-02 21:05"
updated_date: "2026-12-02 21:05"
labels:
  - finance
dependencies:
  - SC-7.25
  - SC-7.13
parent_task_id: SC-7
priority: P2
paths_owned:
  - "backend/src/pce/scorecard.py"
  - "backend/src/pce/report.py"
  - "backend/tests/test_scorecard.py"
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs:
  - ".claude/rules/finance.md"
---

> **One-liner**: Check on the pilot that the confidence score predicts how far the final reviewed cost moves, then (with Ale's approval) print it in the client report.

## Description

### Context

SC-7.25 scores data confidence as an equal-weight average of four parts. The weights are a proposal. A client-facing
score must mean something measurable: a "Strong" review should change little after analyst review and new documents.

### User Flow Impact

Client report gains one line "Data confidence: Supported (72/100)" with a one-sentence explanation, only after
calibration and Ale's approval (rule 9: client-facing finance semantics).

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Record score and all-in cost at first analysis and at approval for each pilot review (audit log already holds the history).
2. Fit weights so the band orders the absolute change in all-in bps; publish the table in COST_PROTOCOL.md.
3. Swap the coverage count for the per-figure tier score of SC-7.13 once it exists.
4. Report line in EN and IT, behind Ale's per-PR approval.

### Risks & Follow-ups

Ten pilot reviews is a small sample: keep bands coarse.

## Acceptance Criteria

- [ ] #1 Calibration table (score band vs median change in bps) is in COST_PROTOCOL.md with its sample size
- [ ] #2 The report never shows a score for a review with no known cost

## Implementation Notes

## Outcome

## Issues Encountered
