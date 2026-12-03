---
id: SC-7.13
title: Cost claims, source tiers and per-figure confidence score
status: "Done"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-x9vvsh"
pr: "https://github.com/rossotti-alessandro/PortfolioCostEngine/pull/109"
created_date: "2026-11-25 20:50"
updated_date: "2026-12-03 10:03"
labels:
  - finance
dependencies:
  - SC-7.12
parent_task_id: SC-7
priority: P1
paths_owned:
  - "backend/src/pce/finance/claims.py"
  - "backend/src/pce/finance/ledger.py"
  - "backend/tests/unit/finance/test_claims.py"
spec_ref: docs/research/COST_PROTOCOL.md
rule_refs:
  - ".claude/rules/finance.md"
---

> **One-liner**: Let one cost carry several sources, pick the winner by fixed rules, and give every figure a 0-100 confidence score.

## Description

### Context

FeeAtom has one measurement and a flat evidence list. There is no source tier, no record of competing values, and no confidence score, so cross-validation and conflict review cannot be expressed.

### User Flow Impact

Each number shows its score band (Verified, Supported, Indicative) and the sources behind it; conflicts become review points.

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. CostClaim model: fee code, value, basis, period, tier T1..T8, as-of, match quality, extraction confidence, evidence.
2. Resolver applying the conflict rules and the score of COST_PROTOCOL.md section 3, deterministic, Decimal only.
3. Figures under 40 excluded from totals and shown as ranges.

### Risks & Follow-ups

Score weights are a proposal; calibrate on the gold set before showing them to clients.

## Acceptance Criteria

- [x] #1 Same-tier disagreement goes to review, never averaged
- [x] #2 Observed beats contractual for the same period; contractual kept as cross-check
- [x] #3 Name-only match capped at 40

## Implementation Notes

- Paths: `backend/src/pce/finance/claims.py` (new), `backend/tests/test_claims.py` (flat tests dir, not
  `tests/unit/finance/`), one hook in `analysis.py` (`scored()` on the current ledger), and the source panel in
  `frontend/src/components/Trace.tsx` with types, `BAND_LABEL` and IT strings. `ledger.py` untouched.
- Tier of a figure: measurement first (observed T1, contractual T2, public tariff T6, illustrative/maximum T8);
  an estimate takes the tier of its documents (EMT T3 at 85, KID/termsheet T3, bank report/statement T4, none T7).
- Adjustments wired today: corroboration within tolerance (+10), conflict beyond tolerance (-20, flagged), rate
  without a base (-15), confirmed by a person (verified flag). Name-only cap, date outside period and reading
  confidence are in `score()` and tested, but no input carries them yet (product costs already match by exact ISIN).
- Deliberately NOT done: excluding figures under 40 from totals (Proposed Approach 3). It changes headline totals,
  only T8 figures (already not counted) fall below 40 today, and the weights are uncalibrated. Left to SC-7.26.
- `resolve()` implements the conflict rules for candidate values; the ledger still holds one atom per cost plus
  corroborating atoms, so the resolver is used by tests and is ready for multi-source claims (SC-7.26 / catalogue).

## Outcome

- **Status**: completed
- Synthetic demo P-1042: 11 KID-based fund costs T3 80 (Supported), 4 charged fees T1 95, 2 charged fees matched by a
  cash debit T1 99, 2 bank aggregates corroborated T4 85; KID examples and maxima T8 20 (not counted anyway).

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-x9vvsh | 5a73817 | 2026-12-03 | Source tiers, conflict rules and per-figure score in the engine, tests |
| claude/project-thread-x9vvsh | c550495 | 2026-12-03 | Score in the evidence panel, EN/IT, demo e2e |

## Issues Encountered

- The demo e2e step 01 timed out at 20 s waiting for seeding on this container (12 s server time plus browser
  and dev server); same failure with the score hook disabled, so not this change. Timeout raised to 90 s.
