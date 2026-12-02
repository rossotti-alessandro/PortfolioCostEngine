---
id: SC-7.25
title: "Client scorecard: cost level, data confidence and saving"
status: "Done"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-x9vvsh"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/99"
created_date: "2026-12-02 20:55"
updated_date: "2026-12-02 21:05"
labels:
  - finance
  - ui
dependencies: []
parent_task_id: SC-7
priority: P1
paths_owned:
  - "backend/src/pce/scorecard.py"
  - "backend/tests/test_scorecard.py"
  - "backend/tests/test_api.py"
  - "backend/src/pce/api.py"
  - "frontend/src/components/Scorecard.tsx"
  - "frontend/src/components/Scorecard.test.tsx"
  - "frontend/src/pages/Costs.tsx"
  - "frontend/src/pages/Prospects.tsx"
  - "frontend/src/lib/it.ts"
  - "frontend/src/lib/types.ts"
  - "frontend/tests/e2e/scorecard.spec.ts"
  - "docs/app/FEATURE_MAP.md"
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

- [x] #1 Missing costs never raise the score: an unknown cell lowers coverage, and cost level says "at least"
- [x] #2 No saving appears when the engine does not claim one
- [x] #3 Every component lists the analysis figures it was computed from
- [x] #4 Scorecard never reads or emits internal economics (tested)

## Implementation Notes

- Lives outside `finance/`: it copies cost and saving from the engine and only counts and divides for confidence,
  so no cost formula changes. Attached in `api.compute` after review and requests; `client_safe` unchanged.
- Synthetic P-1042: confidence 55 (indicative) = coverage 55, evidence 65, checked 0, valued 100; cost CHF 61,449.60
  at least, 142.9 bps; saving CHF 6,520.10 at least; 10 next steps (4 requests, 6 high review points).
- UI: `Fold` under the answer (emphasis stays on the cost), one line per client in the list's Evidence column.
  IT strings in a separate block at the end of `it.ts` (agreed with the SC-8.31 UI thread).
- Feature map `docs/app/FEATURE_MAP.md` with new stories SC-8.32, SC-7.26, SC-2.6, SC-8.33.

## Outcome

- **Status**: completed

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-x9vvsh | dc1e7de | 2026-12-02 | scorecard() and API wiring, unit + API tests |
| claude/project-thread-x9vvsh | b79a150 | 2026-12-02 | Data confidence fold on Costs, score on client list, EN/IT |
| claude/project-thread-x9vvsh | df7c819 | 2026-12-02 | Feature map, scorecard e2e, follow-up stories |

## Issues Encountered

Cloud container needs apt tesseract-ocr (+ita/deu/fra), ghostscript and qpdf before the demo seed works.
