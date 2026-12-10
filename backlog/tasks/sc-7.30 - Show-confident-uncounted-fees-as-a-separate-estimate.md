---
id: SC-7.30
title: Show confident uncounted fees as a separate estimate
status: Done
assignee: []
owner: "Close gaps for production-ready FeeLens"
model: "claude-opus-5-5"
progress: 100
branch: "local-sc-7.30"
pr: ""
created_date: "2026-12-09 20:40"
updated_date: "2026-12-09 20:36"
labels:
  - finance
  - ui
dependencies:
  - SC-11.17
parent_task_id: SC-7
priority: P1
paths_owned:
  - "backend/src/pce/candidates.py"
  - "backend/src/pce/api.py"
  - "backend/src/pce/settings.py"
  - "backend/tests/test_candidates.py"
  - "backend/tests/test_settings.py"
  - "frontend/src/pages/Costs.tsx"
  - "frontend/src/pages/Settings.tsx"
  - "frontend/src/lib/types.ts"
  - "frontend/src/lib/it.ts"
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs:
  - ".claude/rules/finance.md"
---

> **One-liner**: Fee amounts the general reader saw with high confidence but no parser counted appear as a labelled range beside the total, so the automatic result shows what may still be missing without ever changing the verified figure.

## Description

### Context

The general finder (`fee_mention` facts) finds fees the layout parsers miss, but they never count until a person
accepts them. Before review the automatic result can therefore understate the cost with no hint of how much.
Gap A3 of the 2026-12-09 production gap analysis; Ale chose "auto policy" as the fourth story.

### User Flow Impact

- Costs page: a row "Possible further fees, not in the total" with a low–high range; opening it lists each
  amount with its bank and label. Accepting one in Documents moves it into the total and out of the range.
- Settings: "Show possible further fees" (on by default), senior and admin can switch it off.

### Proposed Approach

Pure function `pce.candidates.candidate_range` over the fee mentions; `compute()` adds `possible_costs`.
Only annual billed fees (taxonomy: incidence `billed`, recurrence `recurring`), in client documents, in the base
currency, with the fee word on the row label, reading confidence ≥ 0.9, unambiguous separators, not a total line,
not already counted for the same bank and fee (an all-in fee covers layers L1–L2). Low = largest amount per
fee (a summary repeats the detail); high = sum of distinct amounts (quarterly lines).

### Risks & Follow-ups

Finance semantics (an estimate shown next to the total): rule 9, Ale approves the PR. Amounts in other
currencies are left out rather than converted; a follow-up can convert with the reference FX.

## Acceptance Criteria

- [x] #1 Confident uncounted annual billed fees appear as a low–high range with their sources; the verified total never changes
- [x] #2 Rates, accepted or rejected mentions, per-trade/one-off/credit fees, product documents, other currencies, heading-only context, ambiguous separators, low confidence and total lines are left out
- [x] #3 A fee already counted for the same bank, or covered by a counted all-in fee, is not repeated
- [x] #4 The firm can switch the range off in Settings; the change is logged

## Implementation Notes

- `pce/candidates.py`: `candidate_range(mentions, documents, counted, base_ccy)`; filters as in the approach,
  institution matched with `analysis.inst_key`, total lines with `extraction.verify.TOTAL_WORDS`.
- `api.compute()`: `result["possible_costs"]` after the analysis, from open `fee_mention` facts and the counted
  (not unknown) atoms of the current ledger; `None` when the firm switched it off.
- `settings.Settings.possible_costs` (default on; it never changes a verified total), checkbox on Settings.
- Costs page: `PossibleRow` under the hidden-cost row, folded list of amounts with bank and label, EN and IT.

## Outcome

- **Status**: completed
- Tests: `test_candidates.py` (range low/high and dedupe of repeated amounts, 13 kinds of mention left out,
  no repeat of counted or all-in-covered fees), `test_settings.py` (switch off hides the range, total unchanged).
- Not measured: how often the range fires on real client statements (the benchmark fee pages are mostly product
  documents, which this rule leaves out on purpose).
- Gate: GATE PASSED.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-kxlevl | 25591e8 | 2026-12-09 | show confident uncounted fees as a range |

## Issues Encountered
