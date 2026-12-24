---
id: SC-5.66
title: Client statements are recognised again
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-6"
progress: 5
branch: "claude/sc-5.66-statement-type"
pr: ""
created_date: "2026-12-24 17:30"
updated_date: "2026-12-24 18:32"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/src/pce/extraction/vocab.py
  - backend/tests/test_classify_statements.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/finance.md", ".claude/rules/testing.md"]
---

> **One-liner**: A real client statement is typed as a statement, not as a price list, so its holdings are read.

## Description

### Context
The judge run of 24 Dec on real statements: Fidelity US typed as a price list since SC-5.48 (34 holdings to 0), Edward Jones too; 2 of 10 statements right.

### Proposed Approach
Statement words that print next to an account value; a price-list row must carry a price. Measured on the 331 real documents.

## Acceptance Criteria

- [ ] #1 Fidelity US is a statement again and its 34 holdings are read
- [ ] #2 No document type gets worse on the 331 documents, count per type reported

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
