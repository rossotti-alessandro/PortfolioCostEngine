---
id: SC-9.15
title: Judge run on 24 Dec main, with the judge itself tested
status: "Done"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 100
branch: "claude/sc-9.15-judge-v2"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/220"
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 20:44"
labels:
  - evaluation
dependencies: []
parent_task_id: SC-9
priority: P1
paths_owned:
  - frontend/tests/e2e/qa-tester.spec.ts
  - backend/src/pce/evaluation/qa_judge/**
  - backend/tests/test_qa_judge.py
  - docs/research/QA_JUDGE.md
  - data/qa/**
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: the tester drives the new screens and the judge's own hit rate is measured on planted errors.

## Description

### Context
Main changed since 16 Dec (document names, table and card views, check list, questions, client data export). A judge score means little until the judge is tested: we do not know how many real errors it misses.

### Proposed Approach
1. Tester: new document rows, all values by document, Ask the documents, internal page as senior reviewer. 2. Planted errors: known defects written into the recorded screens, blind to the judge; report hits, misses and false alarms with 95% bounds. 3. Run the SYNTHETIC pack and the real bundles; triage; write up.

## Acceptance Criteria

- [x] #1 The tester reaches every prospect screen on main in EN/IT, desktop and phone
- [x] #2 Planted-error run reports sensitivity and false alarms with 95% bounds
- [x] #3 Two real bundles (statements, cost-reports-1) compared with the 16 Dec run
- [x] #4 Findings confirmed in the data and filed or fixed

## Implementation Notes

## Outcome

Demo pack: 6 of 10 areas passed before the fixes, 8 of 10 after, no blockers. The judge finds 23 of 25 planted errors; 54 of 75 findings are real. Two real bundles (statements, first cost-report bundle) compared with 16 Dec by the checks only, not judged; the other 15 were not re-run. Fixes: SC-5.62, SC-5.66, SC-8.42, SC-8.43, SC-8.44.

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-9.15-judge-v2 | 2d99bd4 | 2026-12-24 | see Outcome |
