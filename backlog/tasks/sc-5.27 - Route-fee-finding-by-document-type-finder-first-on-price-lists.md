---
id: SC-5.27
title: Route fee finding by document type, finder first on price lists
status: "In Progress"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 5
branch: "local-sc-5.27"
pr: ""
created_date: "2026-12-11 14:00"
updated_date: "2026-12-12 22:40"
labels:
  - evaluation
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_extraction*.py
spec_ref: docs/research/MODEL_FACTORY.md
rule_refs: [".claude/rules/extraction.md"]
---

> **One-liner**: The app finds 2-4 points fewer fee figures than its own finder alone, except on KIDs, fund reports and statements where its type parsers win: route per document type.

## Description

### Context
Model factory 2026-12-11, paired on the same 813 figures, finder alone vs app: clean +4.2 pts [0.8, 8.6], scan +2.7, photo +2.2, fax-like +3.1, dark photo +3.2, all Holm p < 0.001. Losses are 'located mislabelled' (app 50 vs finder 24 on clean pages): the app relabels or replaces finder facts on custody tariffs, cost disclosures and annual cost reports. KIDs, fund reports and statements: app equal or better.

### User Flow Impact
See one-liner.

### Performance / Efficiency Impact
See approach.

### Proposed Approach
1. Find where extract() drops or relabels finder facts on tariffs and cost reports. 2. Keep both labels or prefer the finder's on those types. 3. Re-run the factory and the KID gold (no KID value may change).

### Risks & Follow-ups
Re-run `python -m pce.evaluation.factory` before and after; quote held-out numbers.

## Acceptance Criteria

- [ ] #1 Factory: app found >= finder alone on every family with n >= 50, no condition worse.
- [ ] #2 KID gold 88/88 unchanged; scorecard unchanged or better.

## Implementation Notes

## Outcome

- **Status**:

## Issues Encountered
