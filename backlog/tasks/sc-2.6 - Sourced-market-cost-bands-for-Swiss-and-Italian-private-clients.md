---
id: SC-2.6
title: Sourced market cost bands for Swiss and Italian private clients
status: "Done"
assignee: []
owner: "Define client cost score and key features"
model: "claude-opus-5-5"
progress: 100
branch: "claude/project-thread-x9vvsh"
pr: ""
created_date: "2026-12-02 21:05"
updated_date: "2026-12-03 10:44"
labels:
  - research
dependencies: []
parent_task_id: SC-2
priority: P2
paths_owned:
  - "docs/research/MARKET_COST_BANDS.md"
  - "docs/research/SOURCE_REGISTER.md"
  - "data/reference/market_cost_bands.csv"
spec_ref: docs/research/SOURCE_REGISTER.md
rule_refs: []
---

> **One-liner**: Find published, citable all-in cost ranges (mandate, advisory, execution-only; CH and IT) so the scorecard can say "above the market range" with a source, not a guess.

## Description

### Context

The scorecard compares a client's cost only with the Safe Capital proposal. There is no sourced market reference in
the repo, and the product rule forbids an invented one.

### User Flow Impact

Once sourced, the scorecard adds "market range for discretionary mandates in Switzerland: X-Y bps (source, year)".

### Performance / Efficiency Impact

No measurable impact.

### Proposed Approach

1. Search public studies (e.g. regulator and consumer-body reports, bank price surveys, academic papers) with year, sample and definition of "all-in".
2. Record each in SOURCE_REGISTER.md with licence; CSV with service type, country, low, high, source, year.
3. Reject any figure whose cost definition differs from FEE_TAXONOMY layers; say why.

### Risks & Follow-ups

Ranges may exist only for fund OCFs, not all-in private-banking cost; then report that and keep the proposal-only comparison.

## Acceptance Criteria

- [x] #1 Every band cites a public source, year and definition; none is estimated by us
- [x] #2 Bands that mix cost definitions are listed as rejected, with the reason

## Implementation Notes

## Outcome

No public source gives an all-in (L1-L5) cost range for Swiss or Italian private clients, so the scorecard keeps the
proposal-only and firm-only comparison. Two narrower references are recorded with their definitions in
`docs/research/MARKET_COST_BANDS.md` and `data/reference/market_cost_bands.csv`: ESMA 2026 UCITS ongoing charges
(product layer L4, EU) and moneyland.ch 2026 five cheapest Swiss mandates by size (L1 + L4, low end only). Rejected:
ESMA total-cost row (different annualisation), press "1-2% all-in" figures (no sample or definition), the 2021
moneyland study (superseded). Consob Dec 2024 could not be read (bot challenge); listed as failed for a manual read.
Nothing is wired into the app; using a band in the scorecard needs its own story.

## Issues Encountered

Consob site refuses automated fetches (bot challenge); not circumvented.

## Branch & Commits

| Branch | Hash | Date | Description |
| ------ | ---- | ---- | ----------- |
| claude/project-thread-x9vvsh | 7de03c6 | 2026-12-03 | Market cost references, CSV, register rows |
