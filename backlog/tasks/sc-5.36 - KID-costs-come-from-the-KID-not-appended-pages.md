---
id: SC-5.36
title: KID costs come from the KID, not from pages appended after it
status: Done
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 100
branch: "claude/sc-5.36-kid-costs-kid-only"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/153"
created_date: "2026-12-16 22:35"
updated_date: "2026-12-16 22:34"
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

- [x] #1 Goldman autocallable KID: no FUND_TRANSACTION 2.00%; ongoing 0.50% unchanged.
- [x] #2 Unit test; KID gold and every other public KID unchanged.

## Implementation Notes

- `parsers._KID_LAST_SECTION`: "Other relevant information" in EN, DE, FR, IT, ES, NL, as a one-cell
  line. `parse_kid` stops reading cost rows at it, but only once a cost rate has been read: some KIDs
  print the same words as a label in the product description on page 1.

## Outcome

- **Status**: completed
- All 185 public KIDs (PRIIPs, FinSA, insurance KIDs, DIPs) re-extracted before and after: one product
  cost changed, the Goldman autocallable FUND_TRANSACTION 2.00% (gone; ongoing 0.50% unchanged). KID
  gold therefore unchanged.

## Issues Encountered

- The first version ended at any "Sonstige zweckdienliche Angaben" line and dropped all costs of a
  Candriam KID that uses the words as a page-1 label; fixed by requiring the cost table first.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/sc-5.36-kid-costs-kid-only | cec6b21 | 2026-12-16 | fix: KID costs from the KID only |
