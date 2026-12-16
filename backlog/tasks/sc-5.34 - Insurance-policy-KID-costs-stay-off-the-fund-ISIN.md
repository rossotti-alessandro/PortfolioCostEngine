---
id: SC-5.34
title: Insurance policy KID costs stay off the underlying fund's ISIN
status: "In Progress"
assignee: []
owner: "Verify FeeLens works with LLM-judge QA"
model: "claude-opus-5-5"
progress: 5
branch: "claude/sc-5.34-insurance-kid-wrapper"
pr: ""
created_date: "2026-12-16 22:05"
updated_date: "2026-12-16 21:52"
labels:
  - extraction
dependencies: []
parent_task_id: SC-5
priority: P1
paths_owned:
  - backend/src/pce/extraction/parsers.py
  - backend/tests/test_insurance_kid.py
spec_ref: docs/research/QA_JUDGE.md
rule_refs: [".claude/rules/extraction.md", ".claude/rules/finance.md"]
---

> **One-liner**: An insurance policy's KID (wrapper costs) no longer gives its costs to the ETF it invests in, so a client holding that ETF directly is not charged the policy's 1.00%.

## Description

### Context

SC-9.14 wide run (docs/research/QA_JUDGE.md, blocker 3): the Alte Leipziger unit-linked insurance KID
for its iShares MSCI World option prints the ETF's ISIN IE00B4L5Y983. `parse_kid` takes the first valid
ISIN on the document and stores the policy's costs (entry 0.20%, ongoing 1.00%) as product costs of
that ISIN. Product costs match holdings by exact ISIN, so any client holding the ETF directly would
inherit the wrapper's costs.

### User Flow Impact

The policy's costs stay visible on the KID, not linked to a holding, with a warning saying why.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. `parsers.parse_kid`: when the first lines of page 1 name an insurer or an insurance contract
   (Versicherung, assicurazione, vita, polizza, life insurance, assurance vie, contrat d'assurance),
   the KID is a policy: emit its costs without an ISIN and warn.
2. Check the rule on every public KID in the corpus: insurance KIDs caught, fund KIDs untouched.

### Risks & Follow-ups

A policy KID's costs are not yet linked to the policy as a holding (statements rarely list the policy
with an identifier); the analyst reads them on the document.

## Acceptance Criteria

- [ ] #1 Alte Leipziger: no product cost on IE00B4L5Y983; a warning explains why.
- [ ] #2 Every fund KID in the corpus keeps its ISIN (unit test plus corpus check).

## Implementation Notes

## Outcome

- **Status**: completed

## Issues Encountered

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
