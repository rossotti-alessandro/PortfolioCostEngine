---
id: SC-7.25
title: "Client scorecard: cost level, data confidence and saving"
status: "In Progress"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 5
branch: "claude/project-thread-x9vvsh"
pr: ""
created_date: "2026-12-02 20:55"
updated_date: "2026-12-02 20:48"
labels:
  - finance
  - ui
dependencies: []
parent_task_id: SC-7
priority: P1
paths_owned:
  - "backend/src/pce/scorecard.py"
  - "backend/tests/unit/test_scorecard.py"
  - "backend/src/pce/api.py"
  - "frontend/src/components/Scorecard.tsx"
  - "frontend/src/components/Scorecard.test.tsx"
  - "frontend/src/pages/Costs.tsx"
  - "frontend/src/lib/it.ts"
  - "docs/product/FEATURE_MAP.md"
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs:
  - ".claude/rules/finance.md"
  - ".claude/rules/frontend.md"
---

> **One-liner**: One explainable scorecard per client: what the portfolio costs, how sure we are, and what switching would save, each traced to the analysis figures it comes from.

## Description

### Context

The analysis payload has every ingredient (all-in cost and bps, unknown atoms, coverage matrix, measurement mix,
verified share, comparison with the proposal, hidden-cost range, missing-document requests, review points), but
nothing condenses them into a per-client view. An analyst has to read four pages to answer "is this a good
prospect and can I trust the number?".

### User Flow Impact

The Costs page opens with a scorecard: cost level (bps, "at least" when costs are missing), data confidence
0-100 with its four components shown, saving versus the proposal (only when a saving is claimed), the
hidden-cost range kept apart, and the next actions that would raise confidence.

### Performance / Efficiency Impact

Pure function over the existing payload, O(atoms). No measurable impact.

### Proposed Approach

1. `pce/scorecard.py`: `scorecard(analysis) -> dict`, Decimal only, reads only client-safe keys (never `internal`).
2. Data confidence = plain average of the components that apply: coverage (known or not-applicable cells of the
   expected-cost matrix), evidence quality (share of known cost observed or contractual), checked by a person
   (verified share), assets valued in base currency. Bands from COST_PROTOCOL.md section 3.
3. Cost level and saving are copied from the engine, never recomputed; no saving shown when the engine does not claim one.
4. `api.compute` attaches it; the client-safe filter keeps working (test).
5. `Scorecard.tsx` on Costs, EN/IT labels.

### Risks & Follow-ups

Equal component weights are a proposal: calibrate on the pilot. No external peer benchmark yet: no sourced Swiss
cost bands exist in the repo, so the cost level is compared with the proposal only (follow-up story).

## Acceptance Criteria

- [ ] #1 Missing costs never raise the score: an unknown cell lowers coverage, and cost level says "at least"
- [ ] #2 No saving appears when the engine does not claim one
- [ ] #3 Every component lists the analysis figures it was computed from
- [ ] #4 Scorecard never reads or emits internal economics (tested)

## Implementation Notes

## Outcome

## Issues Encountered
