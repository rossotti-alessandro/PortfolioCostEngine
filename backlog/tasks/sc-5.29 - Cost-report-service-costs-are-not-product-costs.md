---
id: SC-5.29
title: Cost report service costs are not read as product costs
status: "In Progress"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 50
branch: "claude/project-thread-i4h59v"
pr: ""
created_date: "2026-12-12 23:00"
updated_date: "2026-12-12 23:00"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_cost_report_sections.py
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: Prose above an ex-post cost table ("the product cost includes ... a third party") switched every following row to product costs, so the bank's service costs became the reported product-cost figure.

## Description

### Context
Model factory loss analysis of 12 Dec (SC-17.14 data): on the public HSBC costs-and-charges example the
table rows "Service costs 21,000" and its sub-lines are read as `reported:product_costs`.
`parse_cost_report` keeps a sticky section; any line containing "product cost" or "third-party" opens the
product section, including long explanatory sentences, and nothing reopens the service section.
`analysis.py` uses the first `reported_product_costs` fact of a cost report for the ex-post fallback and
the reconciliation, so the wrong row changes the client result.

### User Flow Impact
The reconciliation against the bank's own ex-post report compares against service costs instead of
product costs.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. A line longer than 80 characters (prose) opens no section.
2. A "Service costs" / "Costi dei servizi" / "Dienstleistungskosten" / "Coûts des services" row heading
   reopens the service section.
3. Dump every cost report's facts before and after; read each change.

### Risks & Follow-ups
A real section heading longer than 80 characters would no longer open its section: the dump shows it.

## Acceptance Criteria

- [ ] #1 SYNTHETIC test with the HSBC layout: the first product-cost fact is the product-cost row.
- [ ] #2 Every changed fact across the public cost reports is read and justified (below).

## Implementation Notes

## Outcome

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
