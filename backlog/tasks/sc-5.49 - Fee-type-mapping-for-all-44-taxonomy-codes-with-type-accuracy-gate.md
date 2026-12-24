---
id: SC-5.49
title: Fee-type mapping for all 44 taxonomy codes with type-accuracy gate
status: To Do
assignee: []
owner: ""
model: ""
progress: 0
branch: ""
pr: ""
created_date: "2026-12-19 16:00"
updated_date: "2026-12-19 16:00"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/vocab.py
  - backend/tests/test_vocab_mapping.py
  - data/gold/fees.txt
spec_ref: docs/research/MAPPING_AUDIT.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: Name the right fee type for every figure (44 codes, EN/DE/FR/IT), so fewer figures wait for a person and none is filed in the wrong layer.

## Description

### Context
MAPPING_AUDIT.md (2026-12-19): `map_fee_label` knows 11/44 codes; 24% of gold labels that name a type are typed
right; VAT and FX are matched first (custody incl. VAT -> VAT_ON_FEES); a rebate on brokerage is typed as brokerage.

### User Flow Impact
More figures arrive typed and counted; fewer review items; no rebate shown as a cost.

### Performance / Efficiency Impact
No measurable impact (regex table).

### Proposed Approach
1. Build the label table from `fee_taxonomy.csv` plus a terms column (EN/DE/FR/IT).
2. Longest/most specific match wins; VAT and FX only as head noun.
3. Negative terms and rebate sign.
4. `fee_code` per gold label; scorer reports type accuracy.

### Risks & Follow-ups
Taxonomy semantics change needs Ale's approval (AGENTS.md rule 9). Document-type gaps (insurance FIB, ex-ante sheets) as a follow-up.

## Acceptance Criteria

- [ ] #1 Every taxonomy code has terms in four languages; test covers each
- [ ] #2 ≥ 90% type accuracy on typed held-out gold labels; 0 rebates typed as cost
- [ ] #3 Phrases in MAPPING_AUDIT.md map correctly

## Implementation Notes

## Outcome

- **Status**: 

## Issues Encountered
