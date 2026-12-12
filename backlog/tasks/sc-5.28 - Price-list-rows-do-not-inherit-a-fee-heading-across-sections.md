---
id: SC-5.28
title: Price-list rows do not inherit a fee heading across sections
status: "In Progress"
assignee: []
owner: "Raise FeeLens result quality for pilot"
model: "claude-opus-5-5"
progress: 5
branch: "local-sc-5.28"
pr: ""
created_date: "2026-12-12 21:50"
updated_date: "2026-12-12 21:38"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_tariff*.py
spec_ref: docs/research/FEE_TAXONOMY.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: A commission row under an unrelated all-caps heading kept the custody section of an earlier page, so BNL's 0.5% "compenso titoli" commission became an accepted custody rate.

## Description

### Context
ocrbench re-check of 12 Dec (SC-17.15): of the 4 wrong figures left among counted fees, one is real.
`parse_tariff` opens a section on a fee heading ("DIRITTI DI CUSTODIA ...") and keeps it until the next fee
heading; headings with no fee word ("COMPENSO TITOLI", "ACCREDITO CEDOLE") do not close it. A row whose
label says "commission" then takes the old section's code: `rule:CUSTODY_FEE:rate 0.500` on BNL page 2.

### User Flow Impact
A wrong custody rate could be applied to the client's holdings when the tariff is used for an estimate.

### Performance / Efficiency Impact
No measurable impact.

### Proposed Approach
1. An all-caps heading without a fee word closes the open section (mixed-case sub-headings still keep it).
2. Dump every price list's rule facts before and after; read each change.

### Risks & Follow-ups
Other tariffs may rely on an all-caps sub-heading keeping the section: the dump shows them.

## Acceptance Criteria

- [ ] #1 BNL page 2 commission is no custody rate (test on a SYNTHETIC page with the same layout).
- [ ] #2 Every other changed rule fact across the public price lists is read and justified.

## Implementation Notes

## Outcome

- **Status**:

## Issues Encountered
