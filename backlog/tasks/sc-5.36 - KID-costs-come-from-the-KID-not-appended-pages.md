---
id: SC-5.36
title: KID costs come from the KID, not from pages appended after it
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.36-kid-costs-kid-only"
pr: ""
created_date: "2026-12-16 22:35"
updated_date: "2026-12-16 22:13"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_kid_appended_pages.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A distributor's cost estimate printed after a KID ("Frais de courtage 2,00%") no longer becomes the product's yearly transaction cost.

## Description

### Context

SC-9.14 wide run (docs/research/QA_JUDGE.md, blocker 5): a public Goldman Sachs autocallable KID
(French) is followed by two pages "Estimation des coûts et frais liés à ce produit structuré" from the
distributor. Its rows "Coûts de transaction | EUR 20,00 | 2,00%" (the distributor's brokerage at
purchase) were read as the product's `FUND_TRANSACTION` 2.00% a year. The KID's own cost table has
no transaction-cost row.

### User Flow Impact

The product's costs are the KID's: ongoing 0.50%, no invented 2% a year.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. `parsers.parse_kid`: the PRIIPs KID ends with the section "Other relevant information" (in each
   language). Cost rows after that heading are not the KID's.
2. Re-extract all public KIDs before and after; review every change.

### Risks & Follow-ups

The distributor's pages hold real costs for the client (brokerage, retrocessions); reading them as a
cost disclosure is a separate story.

## Acceptance Criteria

- [ ] #1 Goldman autocallable KID: no FUND_TRANSACTION 2.00%; ongoing 0.50% unchanged.
- [ ] #2 Unit test; KID gold and every other public KID unchanged.

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
